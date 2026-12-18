from __future__ import annotations

import re
from typing import Any


def _norm(value: Any) -> str:
    return re.sub(r"\\s+", " ", str(value or "").lower().replace("ё", "е"))


def _has(text: str, terms: tuple[str, ...] | list[str]) -> bool:
    for term in terms:
        term = _norm(term)
        if not term:
            continue
        # Short acronyms must match as whole tokens; longer phrases may be substrings.
        if len(term) <= 4 and term.isascii() and term.isalnum():
            if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text):
                return True
        elif term in text:
            return True
    return False


# Candidate capabilities are based on the user's stated experience: SQL/Python,
# BI and reporting, analytical marts/ETL, forecasting/A-B tests, pricing,
# commercial analytics, AI/LLM automation and CRM.
_SKILL_GROUPS: dict[str, tuple[str, ...]] = {
    "sql": ("sql", "postgresql", "ms sql", "t-sql"),
    "python_automation": ("python", "pandas", "beautifulsoup", "bs4", "автоматизация скриптов"),
    "bi_reporting": ("bi", "datalens", "data lens", "power bi", "powerbi", "tableau", "superset", "дашборд", "отчетност", "визуализац"),
    "data_marts_etl": ("etl", "витрин данных", "data mart", "data marts", "интеграция данных", "пайплайн", "аналитических витрин", "dwh"),
    "forecasting_experiments": ("forecast", "прогноз", "временных ряд", "sarima", "arima", "a/b", "ab-тест", "эксперимент", "эластичност"),
    "pricing_commercial": ("pricing", "ценообраз", "цены", "маржин", "промо", "коммерческ аналит", "прайс"),
    "ai_automation": ("llm", "ai", "ии", "rag", "ai agent", "ai-агент", "ml", "ocr", "нейросет", "интеллектуальн автоматизац"),
    "crm_customer": ("crm", "customer experience", "cx", "контактн центр", "удержан", "отток клиент", "клиентск опыт", "клиентск путь"),
}

# Tools/technologies not claimed as hands-on production experience. Their presence
# in a vacancy is surfaced as a gap instead of silently treating them as a match.
_SPECIALIZED_GAPS: dict[str, tuple[str, ...]] = {
    "clickhouse": ("clickhouse",),
    "dbt": ("dbt",),
    "airflow": ("airflow", "dagster"),
    "big_data": ("spark", "hadoop"),
    "production_ml": ("mlops", "kubeflow", "feature store", "production machine learning"),
}

_ROLE_ANALYST = ("аналитик", "analyst", "аналитика", "analytics", "бизнес-аналит", "business analyst", "product analyst", "продуктов аналит", "bi analyst", "data analyst", "pricing analyst", "маркетингов аналит")
_ROLE_LEAD = ("head of", "lead", "лид", "руководител", "директор", "начальник", "chief", "vp ", "vice president", "manager", "менеджер")
_ROLE_PROJECT = ("project manager", "project lead", "руководител проект", "менеджер проект", "управление проект")
_ROLE_CONTEXT = ("data", "аналит", "ai", "ии", "pricing", "ценообраз", "автоматизац", "crm", "цифров", "коммерческ", "bi", "продукт")
_ROLE_ENGINEERING = ("data engineer", "data scientist", "ml engineer", "ml-разработ", "разработчик", "developer", "инженер")


def _role_score(title: str, text: str) -> float:
    relevant_context = _has(title + " " + text[:5000], _ROLE_CONTEXT)
    if _has(title, _ROLE_ANALYST):
        return 95.0 if _has(title, ("senior", "ведущ", "главн", "lead", "старш")) else 90.0
    if _has(title, _ROLE_PROJECT) and relevant_context:
        return 92.0
    if _has(title, _ROLE_LEAD) and relevant_context:
        return 96.0
    if _has(title, ("product manager", "продуктов менеджер")) and relevant_context:
        return 82.0
    if _has(title, _ROLE_ENGINEERING):
        return 28.0 if not _has(title, ("lead", "руководител", "head")) else 48.0
    if relevant_context:
        return 60.0
    return 30.0


def _hard_skills_score(text: str) -> tuple[float, list[str], list[str]]:
    matched = [name for name, terms in _SKILL_GROUPS.items() if _has(text, terms)]
    # Only assess capability groups actually requested in the vacancy.
    requested = list(matched)
    # Detect specialist requirements that are outside the candidate's stated stack.
    gaps = [name for name, terms in _SPECIALIZED_GAPS.items() if _has(text, terms)]
    if not requested and not gaps:
        return 50.0, matched, gaps
    coverage = 100.0 if requested else 45.0
    penalty = min(45.0, len(gaps) * 9.0)
    return max(0.0, round(coverage - penalty, 2)), matched, gaps


def _domain_score(text: str) -> float:
    groups = {
        "analytics_data": ("аналитик", "аналитика", "analytics", "data", "bi", "dwh"),
        "pricing_commercial": ("pricing", "ценообраз", "маржин", "коммерческ", "промо", "выручк"),
        "horeca_b2b": ("horeca", "ho-re-ca", "ресторан", "общественн питан", "b2b"),
        "crm_customer": ("crm", "customer", "клиентск опыт", "контактн центр", "cx"),
        "finance": ("финанс", "fintech", "банк", "страхован"),
        "product_digital_ai": ("продукт", "product", "ai", "ии", "автоматизац", "цифров трансформац"),
    }
    hits = sum(1 for terms in groups.values() if _has(text, terms))
    return round(35.0 + hits * 13.0, 2) if hits else 25.0


def _management_score(title: str, text: str) -> float:
    leadership = _has(title, _ROLE_LEAD)
    people = _has(text, ("управление команд", "руководство команд", "в подчинении", "развитие сотрудников", "наставнич", "матричн управлен"))
    project = _has(text, ("управление проект", "ведение проекта", "руководство проект", "project management", "roadmap", "бюджет проекта"))
    if leadership and (people or project):
        return 100.0
    if leadership:
        return 85.0
    if people or project:
        return 75.0
    if _has(title, _ROLE_ANALYST) or _has(title, ("senior", "ведущ", "старш")):
        return 60.0
    return 35.0


def score(vacancy: dict[str, Any], criteria: dict[str, Any], eligibility_meta: dict[str, Any]) -> dict[str, Any]:
    title = _norm(vacancy.get("title"))
    description = _norm(vacancy.get("description"))
    text = " ".join(_norm(vacancy.get(k)) for k in (
        "title", "description", "company", "location_raw", "html_text"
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

    hard_points, matched_groups, specialist_gaps = _hard_skills_score(text)
    domain_points = _domain_score(text)
    role_points = _role_score(title, text)
    management_points = _management_score(title, description)
    blocks = {
        "hard_skills": hard_points,
        "domain": domain_points,
        "role_level": role_points,
        "management": management_points,
        "salary": salary_points,
        "format_conditions": 100.0 if eligibility_meta.get("work_format") in ("remote", "hybrid") else 0.0,
    }
    weights = criteria.get("weights", {})
    total = sum(blocks[k] * float(weights.get(k, 0)) for k in blocks)
    thresholds = criteria.get("thresholds", {})
    category = "primary" if total >= float(thresholds.get("primary", 75)) else "secondary" if total >= float(thresholds.get("secondary", 60)) else "below_threshold"
    return {
        "score": round(total, 2),
        "score_unrounded": total,
        "score_blocks": blocks,
        "score_evidence": {
            "matched_skill_groups": matched_groups,
            "specialized_skill_gaps": specialist_gaps,
        },
        "recommendation": category,
    }
