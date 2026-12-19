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
    if not text or re.search(r"\b(usd|eur|gbp|kzt|byn|доллар|евро|тенге)\b", text):
        return None, None
    nums = [int(re.sub(r"\s+", "", x)) for x in re.findall(r"\d[\d\s]{2,}", text)]
    nums = [n for n in nums if 10000 <= n <= 100000000]
    if not nums:
        return None, None
    if re.search(r"\bдо\b", text) and not re.search(r"\bот\b", text):
        return None, max(nums)
    if re.search(r"\bот\b", text) and not re.search(r"\bдо\b", text):
        return min(nums), None
    return min(nums), max(nums) if len(nums) > 1 else min(nums)


def _has_non_rub_salary_currency(value: Any) -> bool:
    if isinstance(value, dict):
        currency = str(value.get("currency") or value.get("currencyCode") or "").upper()
        return bool(currency and currency not in {"RUR", "RUB"})
    text = _plain(value).lower().replace(chr(160), " ")
    return bool(re.search(r"\b(?:usd|eur|gbp|kzt|byn|gel|pln|aed|cny|try)\b|[€$₸]", text))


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
        r"(\d+)\s*[-–—]\s*(\d+)\s*(?:лет|года|год)",
        r"(\d+)\s*\+\s*(?:лет|года|год)",
        r"(\d+)\s*(?:лет|года|год)\s+опыта",
    )
    for pattern in patterns:
        match = re.search(pattern, low)
        if match:
            return int(match.group(1))
    return None


def evaluate(vacancy: dict[str, Any], criteria: dict[str, Any], check_format: bool = True,
             source_format: str | None = None) -> tuple[bool, list[str], dict[str, Any]]:
    candidate = criteria.get("candidate", {})
    reasons: list[str] = []
    status = vacancy.get("active_status", "unknown")
    if candidate.get("require_confirmed_active", True) and status != "active":
        reasons.append("vacancy_inactive" if status == "inactive" else "vacancy_status_unconfirmed")

    body = " ".join(_plain(vacancy.get(k)) for k in (
        "title", "description", "location_raw", "experience_raw", "salary_raw",
        "geo_constraints", "work_format_raw", "country_raw",
    ))

    title = _plain(vacancy.get("title")).lower().replace("ё", "е")
    if re.search(r"\\b(?:junior|младш\w*|ученик|стажер|стажёр|intern|trainee)\\b", title):
        reasons.append("junior_or_training_role")
    sales_role_patterns = (
        r"\bменеджер\w*\s+по\s+продаж",
        r"\bруководител\w*\s+(?:отдела\s+)?продаж",
        r"\bрегиональн\w*\s+менеджер\w*\s+по\s+продаж",
        r"\bдиректор\w*\s+по\s+продаж",
        r"\bhead\s+of\s+sales\b",
        r"\bsales\s+(?:manager|director)\b",
    )
    if any(re.search(pattern, title) for pattern in sales_role_patterns):
        reasons.append("sales_role_forbidden")
    elif re.search(r"\bменеджер\w*\s+по\s+работе\s+с\s+клиент", title):
        analytical_duties = (
            "аналитик", "аналитика", "analytics", "data", "sql", "bi ",
            "отчетност", "отчётност", "ценообраз", "pricing", "прогноз",
            "маржин", "выручк", "customer analytics", "crm analytics",
        )
        if not any(term in body.lower() for term in analytical_duties):
            reasons.append("customer_manager_without_analytics")
    salary_raw = vacancy.get("salary_raw")
    salary_min, salary_max = parse_salary_rub(salary_raw)
    if _has_non_rub_salary_currency(salary_raw):
        reasons.append("salary_currency_not_rub")
    floor = int(candidate.get("salary_floor_rub", 180000))
    if salary_min is None and salary_max is not None:
        if salary_max < floor:
            reasons.append("salary_below_floor")
    elif salary_min is not None and salary_min < floor:
        reasons.append("salary_below_floor")
    elif salary_min is None and salary_max is None and not candidate.get("allow_salary_unspecified", True):
        reasons.append("salary_not_specified")

    content_format = classify_format(body) if check_format else None
    fmt = content_format or source_format
    if check_format:
        allowed = set(candidate.get("allowed_formats", ["remote", "hybrid"]))
        if fmt is not None and fmt not in allowed:
            reasons.append(f"work_format_{fmt}")
        elif fmt is None:
            reasons.append("work_format_not_confirmed")

    experience = _experience_min(body)
    min_exp = int(candidate.get("minimum_experience_years", 3))
    max_exp = int(candidate.get("maximum_experience_years", 6))
    if experience is not None and experience < min_exp:
        reasons.append("experience_below_minimum")
    elif experience is not None and experience > max_exp:
        reasons.append("experience_above_candidate_range")

    return not reasons, reasons, {
        "salary_min_rub": salary_min,
        "salary_max_rub": salary_max,
        "salary_floor_rub": floor,
        "work_format": fmt,
        "work_format_evidence": "vacancy_text" if content_format else ("search_filter" if source_format else "unknown"),
        "experience_min_years": experience,
        "active_status": status,
        "geo_constraints": vacancy.get("geo_constraints", []),
    }
