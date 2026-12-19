from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _parse_time(value: str | None) -> datetime:
    if not value:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)


def merge(registry_path: Path, artifact_dirs: list[Path]) -> dict[str, Any]:
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    vacancies = registry.setdefault("vacancies", {})
    merged_ids: set[str] = set()
    artifact_rows = 0

    for artifact_dir in artifact_dirs:
        for results_path in artifact_dir.rglob("backfill_results.json"):
            stats_path = results_path.with_name("run_stats.json")
            stats = json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.exists() else {}
            fetched_at = stats.get("completed_at") or stats.get("started_at")
            artifact_time = _parse_time(fetched_at)
            rows = json.loads(results_path.read_text(encoding="utf-8"))
            artifact_rows += len(rows)

            for row in rows:
                vacancy_id = str(row.get("vacancy_id") or "")
                if not vacancy_id or not row.get("description"):
                    continue
                entry = vacancies.setdefault(vacancy_id, {
                    "vacancy_id": vacancy_id,
                    "url": row.get("url"),
                    "first_seen_at": fetched_at,
                })
                if entry.get("status") == "title_rejected":
                    continue
                existing_time = _parse_time(entry.get("detail_fetched_at"))
                if entry.get("detail") and existing_time >= artifact_time:
                    continue

                entry["detail"] = row
                entry["detail_fetched_at"] = fetched_at
                entry["status"] = "detail_fetched"
                entry["url"] = row.get("url") or entry.get("url")
                if row.get("title"):
                    entry["title"] = row["title"]
                if row.get("company"):
                    entry["company"] = row["company"]
                if row.get("search_formats"):
                    entry["search_formats"] = sorted(set(entry.get("search_formats", [])) | set(row["search_formats"]))
                if row.get("title_match_reasons"):
                    entry["title_match_reasons"] = sorted(set(entry.get("title_match_reasons", [])) | set(row["title_match_reasons"]))
                entry.pop("last_detail_error", None)
                merged_ids.add(vacancy_id)

    registry["updated_at"] = datetime.now(timezone.utc).isoformat()
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "artifact_rows": artifact_rows,
        "unique_details_merged": len(merged_ids),
        "registry_entries": len(vacancies),
        "cached_details": sum(bool(item.get("detail")) for item in vacancies.values()),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", required=True, type=Path)
    parser.add_argument("--artifact-dirs", required=True, nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(merge(args.registry, args.artifact_dirs), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
