from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from bs4 import BeautifulSoup

from src.collectors.html import HtmlClient
from src.parsers.html import parse_listing, parse_detail
from src.title_filter import match_vacancy_title


def read_yaml(path: str) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def vacancy_id(url: str) -> str | None:
    match = re.search(r"/vacancy/(\d+)", str(url))
    return match.group(1) if match else None


def has_next_listing_page(html: str) -> bool | None:
    """Return True/False when HH pagination is visible, otherwise None."""
    soup = BeautifulSoup(html, "lxml")
    if not soup.select('[data-qa="pager-page"]'):
        return None
    next_link = soup.select_one('[data-qa="pager-next"]')
    return bool(next_link and next_link.get("href"))


def load_registry(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": 1, "vacancies": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("vacancies"), dict):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    raise RuntimeError(f"Registry is unreadable; refusing to overwrite it: {path}")


def run(config_path: str = "config/settings.yml", max_pages: int | None = None) -> Path:
    settings = read_yaml(config_path)
    sources_config = read_yaml(settings["sources_file"])
    title_config = read_yaml("config/title_filters.yml")
    registry_path = Path(settings.get("catalog_registry_file", "data/catalog/registry.json"))
    registry = load_registry(registry_path)
    entries = registry["vacancies"]
    is_baseline = not bool(entries)
    stamp = datetime.now(timezone.utc).isoformat()
    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = Path("data/catalog/runs") / run_stamp
    raw_dir = run_dir / "raw_search"
    raw_dir.mkdir(parents=True, exist_ok=True)

# Rate-limit-aware incremental HTML collection; pacing is configured per source.
# Registry writes are serialized with finalization by the shared Actions concurrency group.
# The workflow persists via merge_registry so stale checkouts cannot overwrite newer finalized records.
    client = HtmlClient(settings["user_agent"], settings.get("timeout_seconds", 25), settings.get("max_retries", 2))
    stats: dict[str, Any] = {
        "started_at": stamp, "mode": "baseline" if is_baseline else "incremental",
        "pages_requested": 0, "pages_saved": 0, "cards_found": 0,
        "unique_ids_in_scan": 0, "baseline_ids": 0, "already_known_ids": 0,
        "new_ids": 0, "title_matches": 0, "title_rejected": 0,
        "details_fetched": 0, "detail_errors": [], "listing_errors": [],
        "searches_total": 0, "searches_completed": 0, "searches_unverified": 0,
        "coverage": "incomplete",
    }
    scan: dict[str, dict[str, Any]] = {}

    for source in sources_config.get("sources", []):
        if not source.get("enabled") or source.get("platform") != "hh":
            continue
        pagination = source.get("pagination", {})
        page_start = int(pagination.get("start_page", 0))
        page_count = max_pages or int(pagination.get("max_pages", 30))
        delay = float(source.get("delay_seconds", 3))
        for search_url in source.get("search_urls", []):
            stats["searches_total"] += 1
            seen_in_search: set[str] = set()
            search_complete = False
            for page in range(page_start, page_start + page_count):
                page_url = client.with_page(search_url, pagination.get("page_parameter", "page"), page)
                fetched = client.get(page_url, delay=delay)
                stats["pages_requested"] += 1
                if fetched.error or fetched.blocked or fetched.status_code is None:
                    stats["listing_errors"].append({"source": source["name"], "url": page_url, "error": fetched.error or "blocked"})
                    break
                filename = f"{source['name']}_page_{page}.html"
                (raw_dir / filename).write_text(fetched.html, encoding="utf-8")
                stats["pages_saved"] += 1
                cards = parse_listing(fetched.html, page_url)
                stats["cards_found"] += len(cards)
                has_next = has_next_listing_page(fetched.html)
                if not cards:
                    if has_next is False:
                        search_complete = True
                    break
                page_ids: set[str] = set()
                for card in cards:
                    vid = vacancy_id(card.get("url", ""))
                    if not vid:
                        continue
                    page_ids.add(vid)
                    item = scan.setdefault(vid, {
                        "vacancy_id": vid, "url": card["url"], "title": card.get("title"),
                        "search_formats": [], "search_urls": [],
                    })
                    if source.get("work_format") and source["work_format"] not in item["search_formats"]:
                        item["search_formats"].append(source["work_format"])
                    if page_url not in item["search_urls"]:
                        item["search_urls"].append(page_url)
                # HH's pager is authoritative: a visible pager without a
                # next-page link means this is the last available page.
                # Do not request page N+1 and misclassify its expected 404.
                if has_next is False:
                    search_complete = True
                    break
                # If pagination markup is absent, avoid guessing from card count.
                if not page_ids or page_ids.issubset(seen_in_search):
                    break
                seen_in_search.update(page_ids)
            if search_complete:
                stats["searches_completed"] += 1
            else:
                stats["searches_unverified"] += 1

    stats["unique_ids_in_scan"] = len(scan)
    new_items: list[dict[str, Any]] = []
    for vid, item in scan.items():
        existing = entries.get(vid)
        if existing:
            stats["already_known_ids"] += 1
            existing["last_seen_at"] = stamp
            existing["search_formats"] = sorted(set(existing.get("search_formats", []) + item["search_formats"]))
            existing["last_title"] = item.get("title") or existing.get("last_title")
            if existing.get("status") == "detail_pending":
                new_items.append(item)
            continue

        entry = {
            "first_seen_at": stamp, "last_seen_at": stamp, "title": item.get("title"),
            "url": item["url"], "search_formats": item["search_formats"],
            "status": "baseline_existing" if is_baseline else "new_unclassified",
        }
        entries[vid] = entry
        if is_baseline:
            stats["baseline_ids"] += 1
        else:
            stats["new_ids"] += 1
            new_items.append(item)

    details: list[dict[str, Any]] = []
    if not is_baseline:
        for item in new_items:
            vid = item["vacancy_id"]
            title = item.get("title") or entries[vid].get("title") or ""
            matched, reasons = match_vacancy_title(title, title_config)
            entry = entries[vid]
            entry["title_match_reasons"] = reasons
            entry["title_checked_at"] = stamp
            if not matched:
                if entry.get("status") != "detail_pending":
                    entry["status"] = "title_rejected"
                stats["title_rejected"] += 1
                continue
            stats["title_matches"] += 1
            detail_delay = float(source.get("detail_delay_seconds", delay))
            detail = client.get(item["url"], delay=detail_delay)
            if detail.error or detail.blocked or detail.status_code is None:
                entry["status"] = "detail_pending"
                stats["detail_errors"].append({"vacancy_id": vid, "url": item["url"], "error": detail.error or "blocked"})
                continue
            parsed = parse_detail(detail.html, item["url"])
            parsed.update({
                "vacancy_id": vid, "search_formats": item["search_formats"],
                "title_match_reasons": reasons, "first_seen_at": entry["first_seen_at"],
            })
            details.append(parsed)
            entry["detail"] = parsed
            entry["detail_fetched_at"] = stamp
            entry["status"] = "detail_fetched"
            entry["detail_fetched_at"] = stamp
            stats["details_fetched"] += 1

    if stats["listing_errors"] or not stats["pages_saved"]:
        stats["coverage"] = "incomplete"
        stats["coverage_note"] = "One or more HH listing requests failed; catalogue coverage is incomplete."
    elif stats["searches_total"] and stats["searches_completed"] == stats["searches_total"]:
        stats["coverage"] = "complete"
        stats["coverage_note"] = "Every enabled HH search seed was collected through the last page indicated by the HH pagination controls."
    else:
        stats["coverage"] = "unverified"
        stats["coverage_note"] = "HH pagination controls were unavailable for one or more search seeds; full coverage could not be verified."
    registry["updated_at"] = stamp
    registry["version"] = 1
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")

    (run_dir / "new_title_matches.json").write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "run_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    with (run_dir / "new_title_matches.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        fields = ["vacancy_id", "title", "company", "salary_raw", "location_raw", "experience_raw", "description", "url", "search_formats", "title_match_reasons", "active_status"]
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(details)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return run_dir


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Daily HH catalogue ID comparison and title-first discovery")
    parser.add_argument("--config", default="config/settings.yml")
    parser.add_argument("--max-pages", type=int, default=None)
    args = parser.parse_args()
    run(args.config, args.max_pages)
