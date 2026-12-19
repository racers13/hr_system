from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _timestamp(value: Any) -> float:
    if not value:
        return 0.0
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except (TypeError, ValueError):
        return 0.0


def merge_registry_data(remote: dict[str, Any], generated: dict[str, Any]) -> dict[str, Any]:
    """Merge a run's registry snapshot onto the latest main-branch registry."""
    merged = dict(remote)
    remote_entries = remote.get("vacancies", {})
    generated_entries = generated.get("vacancies", {})
    if not isinstance(remote_entries, dict) or not isinstance(generated_entries, dict):
        raise ValueError("Both registries must contain a vacancies object")
    entries = {key: dict(value) for key, value in remote_entries.items()}
    for vid, fresh in generated_entries.items():
        if not isinstance(fresh, dict):
            continue
        current = entries.get(vid)
        if current is None:
            entries[vid] = dict(fresh)
            continue
        item = dict(current)
        # Keep the latest observation metadata while preserving details already
        # finalized on main by another successful workflow.
        if _timestamp(fresh.get("last_seen_at")) > _timestamp(item.get("last_seen_at")):
            item["last_seen_at"] = fresh.get("last_seen_at")
            if fresh.get("last_title"):
                item["last_title"] = fresh["last_title"]
            elif fresh.get("title"):
                item["last_title"] = fresh["title"]
        item["search_formats"] = sorted(set(item.get("search_formats", []) + fresh.get("search_formats", [])))
        if _timestamp(fresh.get("title_checked_at")) > _timestamp(item.get("title_checked_at")):
            for key in ("title_checked_at", "title_match_reasons"):
                if key in fresh:
                    item[key] = fresh[key]
        if _timestamp(fresh.get("last_finalized_at")) > _timestamp(item.get("last_finalized_at")):
            item["last_finalized_at"] = fresh["last_finalized_at"]
        if _timestamp(fresh.get("detail_fetched_at")) > _timestamp(item.get("detail_fetched_at")):
            for key in ("detail", "detail_fetched_at"):
                if key in fresh:
                    item[key] = fresh[key]
        # Never downgrade a full detail record because an older snapshot has a
        # pending/rejected status. Keep a pending state only when no detail exists.
        if isinstance(item.get("detail"), dict):
            item["status"] = "detail_fetched"
        elif fresh.get("status") == "detail_pending" or item.get("status") == "detail_pending":
            item["status"] = "detail_pending"
        elif fresh.get("status") == "title_rejected" or item.get("status") == "title_rejected":
            item["status"] = "title_rejected"
        else:
            item["status"] = fresh.get("status") or item.get("status")
        entries[vid] = item
    merged["vacancies"] = entries
    merged["version"] = max(int(remote.get("version", 1)), int(generated.get("version", 1)))
    if _timestamp(generated.get("updated_at")) > _timestamp(remote.get("updated_at")):
        merged["updated_at"] = generated.get("updated_at")
    return merged


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge a generated vacancy registry into the latest checked-out registry")
    parser.add_argument("--generated", required=True)
    parser.add_argument("--target", required=True)
    args = parser.parse_args()
    generated = json.loads(Path(args.generated).read_text(encoding="utf-8"))
    target = Path(args.target)
    remote = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {"version": 1, "vacancies": {}}
    merged = merge_registry_data(remote, generated)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"registry_ids": len(merged["vacancies"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
