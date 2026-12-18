from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml

from src.collectors.html import HtmlClient, SourceStats
from src.filters.eligibility import evaluate
from src.parsers.html import parse_detail, parse_listing
from src.scoring.score import score
from src.storage.output import deduplicate, write_run


def load_yaml(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def run(config_path: str) -> Path:
    settings = load_yaml(config_path)
    sources_cfg = load_yaml(settings["sources_file"])
    criteria = load_yaml(settings["criteria_file"])
    client = HtmlClient(
        settings.get("user_agent", "HRSystemVacancyCollector/0.1"),
        int(settings.get("timeout_seconds", 25)),
        int(settings.get("max_retries", 2)),
    )
    collected: list[dict[str, Any]] = []
    all_stats: list[dict[str, Any]] = []

    for source in sources_cfg.get("sources", []):
        if not source.get("enabled"):
            continue
        stat = SourceStats(source=source["name"])
        pagination = source.get("pagination", {})
        page_param = pagination.get("page_parameter", "page")
        start_page = int(pagination.get("start_page", 0))
        max_pages = int(pagination.get("max_pages", 20))
        delay = float(source.get("delay_seconds", 3))
        listing_items: dict[str, dict[str, Any]] = {}

        for base_url in source.get("search_urls", []):
            if not base_url:
                continue
            for page in range(start_page, start_page + max_pages):
                page_url = client.with_page(base_url, page_param, page)
                fetched = client.get(page_url, delay=delay)
                stat.pages_requested += 1
                if fetched.error or fetched.blocked:
                    stat.warnings.append(f"{page_url}: {fetched.error or 'blocked'}")
                    break
                items = parse_listing(fetched.html, page_url)
                stat.pages_parsed += 1
                stat.cards_found += len(items)
                if not items:
                    break
                before = len(listing_items)
                for item in items:
                    listing_items[item["url"]] = {**item, "source": source["name"], "platform": source.get("platform")}
                if len(listing_items) == before:
                    stat.warnings.append(f"{page_url}: page produced no new unique vacancy URLs; pagination stopped")
                    break

        for item in listing_items.values():
            stat.detail_pages_requested += 1
            fetched = client.get(item["url"], delay=delay)
            if fetched.error or fetched.blocked:
                stat.warnings.append(f"{item['url']}: detail unavailable ({fetched.error or 'blocked'})")
                continue
            stat.detail_pages_fetched += 1
            detail = {**item, **parse_detail(fetched.html, item["url"])}
            eligible, reasons, meta = evaluate(detail, criteria)
            scored = score(detail, criteria, meta)
            detail.update(meta)
            detail.update(scored)
            detail["eligible"] = eligible
            detail["exclusion_reasons"] = reasons
            if eligible and scored["recommendation"] != "below_threshold":
                collected.append(detail)

        stat_dict = stat.__dict__.copy()
        stat_dict["coverage_complete"] = not stat.warnings and stat.pages_parsed < max_pages * max(1, len(source.get("search_urls", [])))
        all_stats.append(stat_dict)

    unique, duplicate_count = deduplicate(collected)
    stats = {
        "sources": all_stats,
        "unique_recommendations": len(unique),
        "duplicates_removed": duplicate_count,
        "coverage_complete": all(s["coverage_complete"] for s in all_stats) if all_stats else False,
        "note": "Coverage is conservative. Reaching a configured page cap is not proof that the catalogue was exhausted.",
    }
    return write_run(unique, stats, settings.get("output_dir", "data/runs"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="HTML-first vacancy collector")
    parser.add_argument("--config", default="config/settings.yml")
    args = parser.parse_args()
    output = run(args.config)
    print(json.dumps({"output_dir": str(output)}, ensure_ascii=False))
