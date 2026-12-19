from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from src.collectors.html import HtmlClient
from src.filters.eligibility import evaluate
from src.parsers.html import parse_detail
from src.scoring.score import score


def read_yaml(path: str) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def extract_experience(text: str) -> str | None:
    normalized = " ".join(text.replace("ё", "е").split())
    patterns = (
        r"(?:опыт работы|опыт)\s*[:—-]?\s*(?:от\s*)?\d+\s*(?:до\s*\d+\s*)?(?:лет|года|год)",
        r"(?:не менее|от)\s*\d+\s*(?:до\s*\d+\s*)?(?:лет|года|год)",
        r"\d+\s*[-–—]\s*\d+\s*(?:лет|года|год)",
        r"\d+\s*\+\s*(?:лет|года|год)",
        r"\d+\s*(?:лет|года|год)\s+опыта",
    )
    for pattern in patterns:
        match = re.search(pattern, normalized, re.I)
        if match:
            return match.group(0)
    return None


def extract_salary(text: str) -> str | None:
    normalized = " ".join(text.replace("\u00a0", " ").split())
    patterns = (
        r"(?:от\s*)?\d[\d ]{3,}\s*(?:[-–—]|до)\s*\d[\d ]{3,}\s*(?:₽|руб\.?|рублей)?(?:\s*(?:на руки|до вычета налогов))?",
        r"от\s*\d[\d ]{3,}\s*(?:₽|руб\.?|рублей)?(?:\s*(?:на руки|до вычета налогов))?",
        r"до\s*\d[\d ]{3,}\s*(?:₽|руб\.?|рублей)?(?:\s*(?:на руки|до вычета налогов))?",
        r"\d[\d ]{3,}\s*(?:₽|руб\.?|рублей)",
        r"\d[\d ]{3,}",
    )
    salary_label_at_end = re.compile(
        r"(?:зарплат\w*|уровень доход\w*|оклад\w*|вознагражден\w*|salary|income)\s*[:—-]?\s*$",
        re.I,
    )
    currency_marker = re.compile(r"(?:₽|руб\.?|рублей|rur|rub|usd|eur|gbp|kzt|byn|\$|€|₸)", re.I)
    for pattern in patterns:
        for match in re.finditer(pattern, normalized, re.I):
            prefix = normalized[max(0, match.start() - 60):match.start()]
            suffix = normalized[match.end():match.end() + 12]
            if salary_label_at_end.search(prefix) or currency_marker.search(match.group(0) + suffix):
                return match.group(0).strip()
    return None


def normalize_salary_raw(value: Any, text: str) -> Any:
    # Preserve structured salary objects (including explicit non-RUB currency).
    if isinstance(value, dict):
        return value
    extracted = extract_salary(text)
    if extracted:
        return extracted
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    # If the page says income is not specified, never reinterpret unrelated
    # dates, percentages or numeric identifiers as a salary.
    if re.search(r"(?:уровень дохода|зарплата|оклад)\s*(?:не указан|не указана|не указано)", text, re.I):
        return None
    if re.search(r"(?:₽|руб\.?|рублей|rur|rub|usd|eur|gbp|kzt|byn|\$|€|₸)", value, re.I):
        return value
    # A bare number without nearby salary context is not reliable salary data.
    return None


def _csv_value(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value



def _cached_detail(entry: dict[str, Any], max_age_hours: int | None = None) -> dict[str, Any] | None:
    detail = entry.get("detail")
    if not isinstance(detail, dict):
        return None
    if not (detail.get("title") or detail.get("description")):
        return None
    if max_age_hours is not None:
        fetched_at = entry.get("detail_fetched_at")
        if not fetched_at:
            return None
        try:
            fetched_dt = datetime.fromisoformat(str(fetched_at).replace("Z", "+00:00"))
            if fetched_dt.tzinfo is None:
                fetched_dt = fetched_dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
        age_seconds = (datetime.now(timezone.utc) - fetched_dt).total_seconds()
        if age_seconds > max_age_hours * 3600:
            return None
    return dict(detail)



# Full-catalog finalization and scoring; registry writes use merge_registry.py.
def run(config_path: str = "config/settings.yml") -> Path:
    settings = read_yaml(config_path)
    criteria = read_yaml(settings["criteria_file"])
    registry_path = Path(settings.get("catalog_registry_file", "data/catalog/registry.json"))
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    entries = registry.get("vacancies", {})
    candidates = [
        (vid, entry) for vid, entry in entries.items()
        if entry.get("status") in {"detail_fetched", "detail_pending"}
        and entry.get("title_match_reasons")
    ]
    stamp = datetime.now(timezone.utc)
    run_dir = Path("data/catalog/runs") / (stamp.strftime("%Y%m%dT%H%M%SZ") + "_finalized")
    run_dir.mkdir(parents=True, exist_ok=True)
    client = HtmlClient(settings["user_agent"], min(int(settings.get("timeout_seconds", 25)), 12), 0)

    all_rows: list[dict[str, Any]] = []
    stats: dict[str, Any] = {
        "started_at": stamp.isoformat(),
        "mode": "finalize_and_score",
        "candidates": len(candidates),
        "details_refetched": 0,
        "details_cached": 0,
        "detail_errors": [],
        "eligible": 0,
        "primary": 0,
        "secondary": 0,
        "below_threshold": 0,
        "excluded": 0,
        "salary_unspecified": 0,
        "experience_unspecified": 0,
        "format_from_search_filter": 0,
    }

    for vid, entry in candidates:
        url = entry.get("url") or f"https://hh.ru/vacancy/{vid}"
        vacancy = _cached_detail(entry, max_age_hours=24)
        if vacancy is not None:
            vacancy["detail_source"] = "cached"
            stats["details_cached"] += 1
        else:
            fetched = client.get(url, delay=3.0)
            if fetched.error or fetched.blocked or fetched.status_code is None:
                stats["detail_errors"].append({"vacancy_id": vid, "url": url, "error": fetched.error or "blocked"})
                vacancy = _cached_detail(entry)
                if vacancy is None:
                    entry["status"] = "detail_pending"
                    continue
                vacancy["detail_source"] = "cached_stale"
                stats["details_cached"] += 1
            else:
                vacancy = parse_detail(fetched.html, url)
                vacancy["detail_source"] = "live"
                entry["detail"] = vacancy
                entry["detail_fetched_at"] = datetime.now(timezone.utc).isoformat()
                stats["details_refetched"] += 1
        vacancy["vacancy_id"] = vid
        vacancy["search_formats"] = entry.get("search_formats", [])
        vacancy["title_match_reasons"] = entry.get("title_match_reasons", [])
        vacancy["first_seen_at"] = entry.get("first_seen_at")
        raw_text = str(vacancy.get("html_text") or vacancy.get("description") or "")
        if not vacancy.get("experience_raw"):
            vacancy["experience_raw"] = extract_experience(raw_text)
        vacancy["salary_raw"] = normalize_salary_raw(vacancy.get("salary_raw"), raw_text)
        formats = entry.get("search_formats", [])
        source_format = "remote" if "remote" in formats else "hybrid" if "hybrid" in formats else None
        eligible, reasons, meta = evaluate(vacancy, criteria, check_format=True, source_format=source_format)
        vacancy.update(meta)
        vacancy["mandatory_pass"] = eligible
        vacancy["exclusion_reasons"] = reasons
        vacancy.update(score(vacancy, criteria, meta))
        vacancy["search_formats"] = formats
        vacancy["title_match_reasons"] = entry.get("title_match_reasons", [])
        vacancy["vacancy_id"] = vid
        vacancy["url"] = url
        vacancy["status"] = "eligible" if eligible else "excluded"
        if not vacancy.get("salary_min_rub") and not vacancy.get("salary_max_rub"):
            stats["salary_unspecified"] += 1
        if not vacancy.get("experience_min_years"):
            stats["experience_unspecified"] += 1
        if meta.get("work_format_evidence") == "search_filter":
            stats["format_from_search_filter"] += 1
        if eligible:
            stats["eligible"] += 1
            if vacancy["recommendation"] == "primary":
                stats["primary"] += 1
            elif vacancy["recommendation"] == "secondary":
                stats["secondary"] += 1
            else:
                stats["below_threshold"] += 1
        else:
            stats["excluded"] += 1
        entry["status"] = "detail_fetched"
        entry["last_finalized_at"] = stamp.isoformat()
        all_rows.append(vacancy)

    all_rows.sort(key=lambda x: (x.get("score", 0), x.get("title", "")), reverse=True)
    shortlist = [x for x in all_rows if x.get("mandatory_pass") and x.get("recommendation") in {"primary", "secondary"}]
    stats["shortlist"] = len(shortlist)
    stats["completed_at"] = datetime.now(timezone.utc).isoformat()
    registry["updated_at"] = stats["completed_at"]
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")

    (run_dir / "all_candidates.json").write_text(json.dumps(all_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "shortlist.json").write_text(json.dumps(shortlist, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "run_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = [
        "vacancy_id", "title", "company", "salary_raw", "salary_min_rub", "salary_max_rub",
        "experience_raw", "experience_min_years", "work_format", "work_format_evidence",
        "search_formats", "active_status", "score", "recommendation", "mandatory_pass",
        "exclusion_reasons", "score_blocks", "title_match_reasons", "url",
    ]
    for name, rows in (("all_candidates.csv", all_rows), ("shortlist.csv", shortlist)):
        with (run_dir / name).open("w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows({k: _csv_value(row.get(k)) for k in fields} for row in rows)

    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return run_dir


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Refetch, normalize, evaluate and score title-matched catalogue vacancies")
    parser.add_argument("--config", default="config/settings.yml")
    args = parser.parse_args()
    run(args.config)
