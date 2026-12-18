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
    text = _plain(value).lower().replace("\u00a0", " ")
    if not text:
        return None, None
    nums = [int(x.replace(" ", "")) for x in re.findall(r"\d[\d ]{2,}", text)]
    if not nums:
        return None, None
    # Avoid treating monthly/hourly metadata as a salary figure; the source
    # text is retained for manual verification in the report.
    nums = [n for n in nums if 10000 <= n <= 100000000]
    if not nums:
        return None, None
    return min(nums), max(nums)


def classify_format(text: str) -> str | None:
    low = text.lower()
    if any(x in low for x in ("удалённо", "удаленно", "remote", "дистанционно")):
        return "remote"
    if any(x in low for x in ("гибрид", "hybrid")):
        return "hybrid"
    if any(x in low for x in ("офис", "на месте работодателя", "office")):
        return "office"
    return None


def evaluate(vacancy: dict[str, Any], criteria: dict[str, Any]) -> tuple[bool, list[str], dict[str, Any]]:
    candidate = criteria.get("candidate", {})
    reasons: list[str] = []
    body = " ".join(_plain(vacancy.get(k)) for k in ("title", "description", "location_raw", "experience_raw", "salary_raw"))
    low = body.lower()

    salary_min, salary_max = parse_salary_rub(vacancy.get("salary_raw"))
    if salary_min is None:
        if not candidate.get("allow_salary_unspecified", True):
            reasons.append("salary_not_specified")
    elif salary_min < int(candidate.get("salary_floor_rub", 200000)):
        # Upper-only ranges are acceptable only when their maximum reaches the floor.
        if salary_max is None or salary_max < int(candidate.get("salary_floor_rub", 200000)):
            reasons.append("salary_below_floor")

    fmt = classify_format(body)
    allowed = set(candidate.get("allowed_formats", ["remote", "hybrid"]))
    if fmt is not None and fmt not in allowed:
        reasons.append(f"work_format_{fmt}")
    elif fmt is None:
        reasons.append("work_format_not_confirmed")

    exp_match = re.search(r"(?:от|from)\s*(\d+)\s*(?:до|[-–])?\s*(\d+)?\s*(?:лет|года|years?)?", low)
    experience = None
    if exp_match:
        experience = int(exp_match.group(1))
        if experience < int(candidate.get("minimum_experience_years", 3)):
            reasons.append("experience_below_minimum")
        if experience > int(candidate.get("maximum_experience_years", 6)):
            reasons.append("experience_above_candidate_range")

    return not reasons, reasons, {
        "salary_min_rub": salary_min,
        "salary_max_rub": salary_max,
        "work_format": fmt,
        "experience_min_years": experience,
    }
