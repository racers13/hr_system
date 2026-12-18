from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def history_key(item: dict[str, Any]) -> str:
    url = str(item.get("url") or "").split("?")[0].rstrip("/")
    match = re.search(r"/vacancy/(\d+)", url)
    if match:
        return "id:" + match.group(1)
    if url:
        return "url:" + url
    title = str(item.get("title") or "").lower().strip()
    company = str(item.get("company") or "").lower().strip()
    return "name:" + title + "|" + company


def load_history(path: str) -> dict[str, Any]:
    file = Path(path)
    if not file.exists():
        return {"version": 1, "vacancies": {}}
    try:
        payload = json.loads(file.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and isinstance(payload.get("vacancies"), dict):
            return payload
    except (OSError, json.JSONDecodeError):
        pass
    return {"version": 1, "vacancies": {}}


def update_history(
    records: list[dict[str, Any]],
    path: str,
    retention_days: int = 45,
) -> dict[str, Any]:
    history = load_history(path)
    entries = history.setdefault("vacancies", {})
    now = datetime.now(timezone.utc)
    stamp = now.isoformat()
    new_count = 0
    previously_seen_count = 0
    emailed_count = 0

    for item in records:
        key = history_key(item)
        if key == "name:|":
            continue
        entry = entries.get(key)
        if entry is None:
            entry = {
                "first_seen_at": stamp,
                "last_seen_at": stamp,
                "seen_count": 1,
                "emailed_at": None,
            }
            entries[key] = entry
            new_count += 1
        else:
            previously_seen_count += 1
            entry["last_seen_at"] = stamp
            entry["seen_count"] = int(entry.get("seen_count", 0)) + 1
        entry.update({
            "url": item.get("url"),
            "title": item.get("title"),
            "company": item.get("company"),
            "source": item.get("source"),
        })
        if entry.get("emailed_at"):
            emailed_count += 1
        item["history_key"] = key
        item["first_seen_at"] = entry["first_seen_at"]
        item["previously_seen"] = entry["seen_count"] > 1
        item["previously_emailed"] = bool(entry.get("emailed_at"))

    cutoff = now - timedelta(days=retention_days)
    for key, entry in list(entries.items()):
        try:
            last_seen = datetime.fromisoformat(entry.get("last_seen_at", ""))
        except (TypeError, ValueError):
            last_seen = now
        if last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)
        if last_seen < cutoff and not entry.get("emailed_at"):
            del entries[key]

    history["updated_at"] = stamp
    history["version"] = 1
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "new_scanned": new_count,
        "previously_scanned": previously_seen_count,
        "previously_emailed": emailed_count,
        "tracked_total": len(entries),
        "retention_days": retention_days,
    }
