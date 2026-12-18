from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import yaml

from src.collectors.html import HtmlClient, SourceStats
from src.parsers.html import parse_listing, parse_detail
from src.filters.eligibility import evaluate
from src.scoring.score import score
from src.storage.output import deduplicate, write_run
from src.storage.history import update_history


def read_yaml(path: str):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def build_search_urls(seed_urls: list[str], directions: list[str]) -> list[str]:
    """Keep supplied seed URLs intact and optionally expand role directions."""
    urls = list(seed_urls)
    seen = set(seed_urls)
    for seed in seed_urls:
        parts = urlsplit(seed)
        base_params = [
            (key, value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if key not in {"page", "salary", "work_format", "text", "search_period", "items_on_page"}
        ]
        for direction in directions:
            for work_format in ("REMOTE", "HYBRID"):
                params = base_params + [
                    ("text", direction),
                    ("work_format", work_format),
                    ("items_on_page", "100"),
                    ("search_period", "14"),
                ]
                url = urlunsplit((
                    parts.scheme, parts.netloc, parts.path,
                    urlencode(params, doseq=True), parts.fragment,
                ))
                if url not in seen:
                    seen.add(url)
                    urls.append(url)
    return urls


def run(
    config_path: str,
    source_filter: str | None = None,
    max_pages: int | None = None,
    collection_only: bool = False,
):
    settings = read_yaml(config_path)
    source_config = read_yaml(settings["sources_file"])
    criteria = read_yaml(settings["criteria_file"])
    query_config = read_yaml(settings["search_queries_file"]) if settings.get("search_queries_file") else {}
    search_directions = query_config.get("search_directions", [])
    client = HtmlClient(
        settings["user_agent"], settings["timeout_seconds"],
        settings.get("max_retries", 2),
    )
    records = []
    checked_vacancies = []
    stats = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "collection_mode": "collection_only" if collection_only else "scored",
        "pages_requested": 0, "pages_parsed": 0, "cards_found": 0,
        "detail_pages_requested": 0, "detail_pages_fetched": 0,
        "cards_checked": 0, "eligible_before_scoring": 0,
        "below_threshold_count": 0, "exclusion_counts": {},
        "excluded_vacancies": [], "blocked_sources": [], "errors": [],
        "duplicates": 0, "listing_duplicates_skipped": 0,
        "coverage": "incomplete",
    }
    seen_detail_urls: set[str] = set()

    for source in source_config["sources"]:
        if not source.get("enabled") or (source_filter and source["name"] != source_filter):
            continue
        pagination = source["pagination"]
        delay = float(source.get("delay_seconds", 3))
        source_stats = SourceStats(source=source["name"])
        if source["platform"] == "hh" and source.get("expand_directions", True):
            search_urls = build_search_urls(source.get("search_urls", []), search_directions)
        else:
            search_urls = source.get("search_urls", [])
        stats.setdefault("search_urls_generated", {})[source["name"]] = len(search_urls)

        for search_url in search_urls:
            page_limit = min(max_pages or pagination["max_pages"], pagination["max_pages"])
            for page in range(pagination["start_page"], pagination["start_page"] + page_limit):
                url = client.with_page(search_url, pagination["page_parameter"], page)
                fetched = client.get(url, delay=delay)
                stats["pages_requested"] += 1
                source_stats.pages_requested += 1

                if fetched.error or fetched.blocked or fetched.status_code is None:
                    stats["errors"].append({
                        "source": source["name"], "url": url,
                        "status": fetched.status_code,
                        "error": fetched.error or "Access challenge / request limit",
                    })
                    if fetched.blocked:
                        stats["blocked_sources"].append(source["name"])
                    break

                stats["pages_parsed"] += 1
                source_stats.pages_parsed += 1
                cards = parse_listing(fetched.html, url)
                stats["cards_found"] += len(cards)
                source_stats.cards_found += len(cards)
                if not cards:
                    stats["errors"].append({
                        "source": source["name"], "url": url,
                        "error": "No vacancy links parsed; HTML structure needs inspection",
                    })
                    break

                for card in cards:
                    detail_url = card.get("url")
                    if not detail_url:
                        continue
                    normalized_url = detail_url.split("?")[0].rstrip("/")
                    if normalized_url in seen_detail_urls:
                        stats["listing_duplicates_skipped"] += 1
                        continue
                    seen_detail_urls.add(normalized_url)

                    stats["detail_pages_requested"] += 1
                    source_stats.detail_pages_requested += 1
                    detail_result = client.get(detail_url, delay=delay)
                    if detail_result.error or detail_result.blocked or detail_result.status_code is None:
                        stats["errors"].append({
                            "source": source["name"], "url": detail_url,
                            "error": detail_result.error or "Detail page blocked",
                        })
                        continue

                    stats["detail_pages_fetched"] += 1
                    source_stats.detail_pages_fetched += 1
                    vacancy = parse_detail(detail_result.html, detail_url)
                    vacancy = {**card, **{key: value for key, value in vacancy.items() if value}}
                    vacancy["source"] = source["platform"]
                    vacancy["search_url"] = search_url
                    vacancy["search_filter_work_format"] = source.get("work_format")
                    vacancy["work_format_source"] = (
                        "hh_search_filter" if source.get("work_format") else "vacancy_content"
                    )

                    stats["cards_checked"] += 1
                    if collection_only:
                        # Keep every successfully fetched detail page for collection-quality review.
                        vacancy["mandatory_pass"] = None
                        vacancy["exclusion_reasons"] = []
                        vacancy["recommendation"] = "not_scored"
                        checked_vacancies.append(vacancy)
                        records.append(vacancy)
                        continue

                    eligible, reasons, eligibility_meta = evaluate(
                        vacancy, criteria,
                        check_format=not source.get("skip_format_check", False),
                        source_format=source.get("work_format"),
                    )
                    vacancy["mandatory_pass"] = eligible
                    vacancy["exclusion_reasons"] = reasons
                    vacancy.update(eligibility_meta)
                    vacancy.update(score(vacancy, criteria, eligibility_meta))
                    checked_vacancies.append(vacancy)

                    if not eligible:
                        for reason in reasons:
                            stats["exclusion_counts"][reason] = stats["exclusion_counts"].get(reason, 0) + 1
                        stats["excluded_vacancies"].append({
                            "title": vacancy.get("title"), "company": vacancy.get("company"),
                            "url": vacancy.get("url"), "reasons": reasons,
                        })
                    else:
                        stats["eligible_before_scoring"] += 1
                        if vacancy["recommendation"] == "below_threshold":
                            stats["below_threshold_count"] += 1
                            stats["excluded_vacancies"].append({
                                "title": vacancy.get("title"), "company": vacancy.get("company"),
                                "url": vacancy.get("url"), "reason": "score_below_60",
                                "score": vacancy.get("score"),
                            })
                        else:
                            records.append(vacancy)

        stats.setdefault("sources", {})[source["name"]] = vars(source_stats)

    history_stats = update_history(
        checked_vacancies,
        settings.get("history_file", "data/history.json"),
        int(settings.get("history_retention_days", 45)),
    )
    stats["history"] = history_stats
    records, duplicate_count = deduplicate(records)
    stats["duplicates"] = duplicate_count
    stats["eligible_after_deduplication"] = len(records)
    stats["coverage"] = "incomplete" if stats["errors"] or not stats["pages_parsed"] else "unverified"
    stats["coverage_note"] = (
        "Unverified means pages were retrieved, but full catalogue coverage has not been proven. "
        "Source pagination totals and selectors must be validated before claiming completeness."
    )
    if collection_only:
        stats["scoring_note"] = "Scoring and candidate eligibility filters were intentionally skipped."
    output = write_run(records, stats, settings["output_dir"])
    print(
        f"Coverage={stats['coverage']} | mode={stats['collection_mode']} "
        f"| pages={stats['pages_parsed']}/{stats['pages_requested']} "
        f"| searches={sum(stats.get('search_urls_generated', {}).values())} "
        f"| cards={stats['cards_found']} | details={stats['detail_pages_fetched']}/{stats['detail_pages_requested']} "
        f"| checked={stats['cards_checked']} | output={len(records)} | report={output}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="HTML-first vacancy collector")
    parser.add_argument("--config", default="config/settings.yml")
    parser.add_argument("--source", default=None, help="Optional source name from config/sources.yml")
    parser.add_argument("--max-pages", type=int, default=None, help="Limit pages per search URL for diagnostics")
    parser.add_argument("--collection-only", action="store_true", help="Save raw parsed vacancies without eligibility filtering or scoring")
    args = parser.parse_args()
    run(args.config, args.source, args.max_pages, args.collection_only)
