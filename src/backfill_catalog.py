from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from src.collectors.html import HtmlClient
from src.parsers.html import parse_detail
from src.title_filter import match_vacancy_title


def read_yaml(path: str) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def run(config_path: str = "config/settings.yml") -> Path:
    settings = read_yaml(config_path)
    title_config = read_yaml("config/title_filters.yml")
    registry_path = Path(settings.get("catalog_registry_file", "data/catalog/registry.json"))
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    entries = registry.get("vacancies", {})
    stamp = datetime.now(timezone.utc).isoformat()
    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = Path("data/catalog/runs") / (run_stamp + "_backfill")
    run_dir.mkdir(parents=True, exist_ok=True)

    client = HtmlClient(settings["user_agent"], settings.get("timeout_seconds", 25), settings.get("max_retries", 2))
    stats: dict[str, Any] = {
        "started_at": stamp,
        "mode": "backfill_existing",
        "baseline_ids": len(entries),
        "candidates": 0,
        "title_matches": 0,
        "title_rejected": 0,
        "details_fetched": 0,
        "detail_errors": [],
    }
    details: list[dict[str, Any]] = []

    for vid, entry in entries.items():
        if entry.get("status") not in {"baseline_existing", "detail_pending", "detail_fetched"}:
            continue
        if entry.get("status") == "detail_fetched" and entry.get("detail"):
            continue
        stats["candidates"] += 1
        title = entry.get("title") or entry.get("last_title") or ""
        matched, reasons = match_vacancy_title(title, title_config)
        entry["title_match_reasons"] = reasons
        entry["title_checked_at"] = stamp
        if not matched:
            entry["status"] = "title_rejected"
            stats["title_rejected"] += 1
            continue

        stats["title_matches"] += 1
        url = entry.get("url") or f"https://hh.ru/vacancy/{vid}"
        fetched = client.get(url, delay=3.0)
        if fetched.error or fetched.blocked or fetched.status_code is None:
            entry["status"] = "detail_pending"
            stats["detail_errors"].append({
                "vacancy_id": vid,
                "url": url,
                "error": fetched.error or "blocked",
            })
            continue

        parsed = parse_detail(fetched.html, url)
        parsed.update({
            "vacancy_id": vid,
            "search_formats": entry.get("search_formats", []),
            "title_match_reasons": reasons,
            "first_seen_at": entry.get("first_seen_at"),
        })
        details.append(parsed)
        entry["detail"] = parsed
        entry["status"] = "detail_fetched"
        entry["detail_fetched_at"] = stamp
        stats["details_fetched"] += 1

    stats["completed_at"] = datetime.now(timezone.utc).isoformat()
    registry["updated_at"] = stats["completed_at"]
    registry["version"] = registry.get("version", 1)
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")

    (run_dir / "backfill_results.json").write_text(
        json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (run_dir / "run_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (run_dir / "backfill_results.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        fields = [
            "vacancy_id", "title", "company", "salary_raw", "location_raw",
            "experience_raw", "description", "url", "search_formats",
            "title_match_reasons", "active_status",
        ]
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(details)

    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return run_dir


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Backfill title filtering and detail pages for the saved HH baseline")
    parser.add_argument("--config", default="config/settings.yml")
    args = parser.parse_args()
    run(args.config)
