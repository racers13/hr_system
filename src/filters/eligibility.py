from __future__ import annotations

import re
from typing import Any


def _plain(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return str(value)
    return str(value)


def parse_salary_rub(value: Any) -> tuple[int | None, int | None]:
    if isinstance(value, dict):
        currency = str(value.get("currency") or value.get("currencyCode") or "").upper()
        if currency and currency not in {"RUR", "RUB"}:
            return None, None
        raw = value.get("value", value)
        if isinstance(raw, dict):
            low = raw.get("minValue", raw.get("value"))
            high = raw.get("maxValue", raw.get("value"))
            try:
                lo = int(float(low)) if low is not None else None
                hi = int(float(high)) if high is not None else lo
                return lo, hi
            except (TypeError, ValueError):
                return None, None
        try:
            number = int(float(raw))
            return number, number
        except (TypeError, ValueError):
            return None, None

    text = _plain(value).lower().replace(chr(160), " ").replace("ё", "е")
    if not text:
        return None, None
    if re.search(r"\b(usd|eur|gbp|kzt|byn|доллар|евро|тенге)\b", text):
        return None, None
    nums = [int(x.replace(" ", "")) for x in re.findall(r"\d[\d ]{2,}", text)]
    nums = [n for n in nums if 10000 <= n <= 100000000]
    if not nums:
        return None, None
    if re.search(r"\bдо\b", text) and not re.search(r"\bот\b", text):
        return None, max(nums)
    return min(nums), max(nums)


def classify_format(text: str) -> str | None:
    low = text.lower().replace("ё", "е")
    if any(x in low for x in ("удален", "дистанцион", "remote", "work from home", "wfh")):
        return "remote"
    if any(x in low for x in ("гибрид", "hybrid")):
        return "hybrid"
    if any(x in low for x in ("офис", "на месте работодателя", "office", "очно")):
        return "office"
    return None


def _experience_min(text: str) -> int | None:
    low = text.lower().replace("ё", "е")
    patterns = (
        r"(?:опыт\s+работы\s*)?(?:не менее|от)\s*(\d+)\s*(?:до\s*(\d+)\s*)?(?:лет|года|год)",
        r"(\d+)\s*[-–]\s*(\d+)\s*(?:лет|года|год)",
        r"(\d+)\s*\+\s*(?:лет|года|год)",
    )
    for pattern in patterns:
        match = re.search(pattern, low)
        if match:
            return int(match.group(1))
    return None


def evaluate(
    vacancy: dict[str, Any],
    criteria: dict[str, Any],
    check_format: bool = True,
    source_format: str | None = None,
) -> tuple[bool, list[str], dict[str, Any]]:
    candidate = criteria.get("candidate", {})
    reasons: list[str] = []
    if candidate.get("require_confirmed_active", True):
        status = vacancy.get("active_status", "unknown")
        if status != "active":
            reasons.append("vacancy_inactive" if status == "inactive" else "vacancy_status_unconfirmed")
    body = " ".join(_plain(vacancy.get(k)) for k in ("title", "description", "location_raw", "experience_raw", "salary_raw", "geo_constraints", "work_format_raw", "country_raw"))

    salary_min, salary_max = parse_salary_rub(vacancy.get("salary_raw"))
    floor = int(candidate.get("salary_floor_rub", 200000))
    if salary_min is None:
        if salary_max is not None and salary_max < floor:
            reasons.append("salary_below_floor")
        elif salary_max is None and not candidate.get("allow_salary_unspecified", True):
            reasons.append("salary_not_specified")
    elif salary_min < floor:
        reasons.append("salary_below_floor")

    fmt = classify_format(body) if check_format else source_format
    if check_format:
        allowed = set(candidate.get("allowed_formats", ["remote", "hybrid"]))
        if fmt is not None and fmt not in allowed:
            reasons.append(f"work_format_{fmt}")
        elif fmt is None:
            reasons.append("work_format_not_confirmed")

    experience = _experience_min(body)
    if experience is not None:
        if experience < int(candidate.get("minimum_experience_years", 3)):
            reasons.append("experience_below_minimum")
        if experience > int(candidate.get("maximum_experience_years", 6)):
            reasons.append("experience_above_candidate_range")

    return not reasons, reasons, {
        "salary_min_rub": salary_min,
        "salary_max_rub": salary_max,
        "work_format": fmt,
        "experience_min_years": experience,
        "active_status": vacancy.get("active_status", "unknown"),
        "geo_constraints": vacancy.get("geo_constraints", []),
    }
