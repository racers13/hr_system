from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import yaml

from src.collectors.html import HtmlClient
from src.parsers.html import parse_listing, parse_detail


def main() -> int:
    parser = argparse.ArgumentParser(description="Bounded live HTML diagnostics for vacancy sources")
    parser.add_argument("--source", required=True)
    parser.add_argument("--max-cards", type=int, default=5)
    args = parser.parse_args()
    max_cards = max(1, min(args.max_cards, 20))

    config = yaml.safe_load(Path("config/sources.yml").read_text(encoding="utf-8"))
    source = next((x for x in config["sources"] if x["name"] == args.source), None)
    if source is None:
        raise SystemExit(f"Unknown source: {args.source}")
    search_urls = source.get("search_urls") or []
    if not search_urls:
        raise SystemExit(f"No diagnostic URL configured for {args.source}")

    pagination = source["pagination"]
    client = HtmlClient(
        "HRSystemSourceDiagnostics/0.1 (public HTML parser validation)",
        timeout=25,
        retries=1,
    )
    page = pagination.get("start_page", 0)
    listing_url = client.with_page(search_urls[0], pagination.get("page_parameter", "page"), page)
    result = client.get(listing_url, delay=1.0)

    report = {
        "source": args.source,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "listing_url": listing_url,
        "http_status": result.status_code,
        "blocked": result.blocked,
        "fetch_error": result.error,
        "cards_found": 0,
        "cards_sampled": [],
        "detail_pages_checked": 0,
    }
    if result.error or result.blocked or not result.html:
        report["status"] = "blocked_or_unavailable"
    else:
        cards = parse_listing(result.html, listing_url)
        report["cards_found"] = len(cards)
        for card in cards[:max_cards]:
            detail_result = client.get(card["url"], delay=1.0)
            item = {
                "url": card["url"],
                "listing_title": card.get("title"),
                "detail_http_status": detail_result.status_code,
                "detail_error": detail_result.error,
                "detail_blocked": detail_result.blocked,
            }
            if detail_result.html and not detail_result.error and not detail_result.blocked:
                detail = parse_detail(detail_result.html, card["url"])
                item.update({
                    "title": detail.get("title"),
                    "company": detail.get("company"),
                    "salary_raw": detail.get("salary_raw"),
                    "work_format_raw": detail.get("work_format_raw"),
                    "country_raw": detail.get("country_raw"),
                    "date_posted": detail.get("date_posted"),
                    "experience_raw": detail.get("experience_raw"),
                    "active_status": detail.get("active_status"),
                    "geo_constraints": detail.get("geo_constraints", []),
                    "description_chars": len(detail.get("description") or ""),
                })
                report["detail_pages_checked"] += 1
            report["cards_sampled"].append(item)
        report["status"] = "ok" if cards else "no_cards_parsed"

    output = Path("data/diagnostics")
    output.mkdir(parents=True, exist_ok=True)
    target = output / f"{args.source}.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
