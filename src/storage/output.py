from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def deduplicate(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    seen: set[str] = set()
    result = []
    duplicates = 0
    for item in records:
        url = str(item.get("url") or "").split("?")[0].rstrip("/")
        vacancy_id = re.search(r"/vacancy/(\d+)", url)
        if vacancy_id:
            key = "id:" + vacancy_id.group(1)
        elif url:
            key = "url:" + url
        else:
            key = "name:" + "|".join((str(item.get("title") or "").lower().strip(), str(item.get("company") or "").lower().strip()))
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        result.append(item)
    return result, duplicates


def write_run(records: list[dict[str, Any]], stats: dict[str, Any], output_dir: str) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder = Path(output_dir) / stamp
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "vacancies.json").write_text(json.dumps(records, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    (folder / "run_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    columns = [
        "title", "company", "salary_raw", "search_filter_work_format",
        "work_format_source", "location_raw", "experience_raw", "date_posted",
        "description", "url", "search_url", "score", "recommendation",
        "exclusion_reasons",
    ]
    with (folder / "vacancies.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in records:
            writer.writerow(row)
    return folder
