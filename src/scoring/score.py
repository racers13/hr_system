from __future__ import annotations

from typing import Any


def _match_score(text: str, terms: list[str]) -> float:
    if not terms:
        return 50.0
    low = text.lower().replace("ё", "е")
    hits = sum(1 for term in terms if term.lower().replace("ё", "е") in low)
    return round(100.0 * hits / len(terms), 2)


def score(vacancy: dict[str, Any], criteria: dict[str, Any], eligibility_meta: dict[str, Any]) -> dict[str, Any]:
    text = " ".join(str(vacancy.get(k) or "") for k in (
        "title", "description", "company", "location_raw"
    ))
    keywords = criteria.get("keywords", {})
    salary_min = eligibility_meta.get("salary_min_rub")
    salary_max = eligibility_meta.get("salary_max_rub")
    floor = int(criteria.get("candidate", {}).get("salary_floor_rub", 180000))
    target = int(criteria.get("candidate", {}).get("salary_target_rub", 200000))
    if salary_min is None and salary_max is None:
        salary_points = 70.0
    elif salary_min is not None and salary_min >= target:
        salary_points = 100.0
    elif salary_min is not None and salary_min >= floor and (salary_max or salary_min) >= target:
        salary_points = 90.0
    elif salary_min is not None and salary_min >= floor:
        salary_points = 80.0
    else:
        salary_points = 60.0

    blocks = {
        "hard_skills": _match_score(text, keywords.get("hard_skills", [])),
        "domain": _match_score(text, keywords.get("domain", [])),
        "role_level": _match_score(text, keywords.get("role", [])),
        "management": _match_score(text, keywords.get("management", [])),
        "salary": salary_points,
        "format_conditions": 100.0 if eligibility_meta.get("work_format") in ("remote", "hybrid") else 0.0,
    }
    weights = criteria.get("weights", {})
    total = sum(blocks[k] * float(weights.get(k, 0)) for k in blocks)
    thresholds = criteria.get("thresholds", {})
    category = "primary" if total >= float(thresholds.get("primary", 75)) else "secondary" if total >= float(thresholds.get("secondary", 60)) else "below_threshold"
    return {"score": round(total, 2), "score_unrounded": total, "score_blocks": blocks, "recommendation": category}
