from __future__ import annotations

import re
from typing import Any


def _norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").lower().replace("ё", "е"))


def _has(text: str, terms: tuple[str, ...] | list[str]) -> bool:
    for term in terms:
        term = _norm(term)
        if len(term) <= 4 and term.isascii() and term.isalnum():
            if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text):
                return True
        elif term and term in text:
            return True
    return False


# Candidate capabilities explicitly supported by the resume and prior work history.
_CANDIDATE_SKILLS: dict[str, tuple[str, ...]] = {
    "sql": ("sql", "postgresql", "ms sql", "t-sql"),
    "python_automation": ("python", "pandas", "beautifulsoup", "bs4"),
    "bi_reporting": ("datalens", "data lens", "power bi", "powerbi", "tableau", "superset", "bi", "дашборд", "отчетност", "визуализац"),
    "data_marts_etl": ("etl", "витрин данных", "data mart", "data marts", "аналитических витрин", "пайплайн"),
    "forecasting_experiments": ("forecast", "прогноз", "временных ряд", "sarima", "arima", "a/b", "ab-тест", "эластичност"),
    "pricing_commercial": ("pricing", "ценообраз", "маржин", "промоэффектив", "коммерческ аналит", "прайс"),
    "ai_automation": ("llm", "ai", "ии", "rag", "ai agent", "ai-агент", "ocr", "нейросет", "интеллектуальн автоматизац"),
    "crm_customer": ("crm", "customer experience", "cx", "контактн центр", "удержан", "отток клиент", "клиентск опыт", "клиентск путь"),
}

_SPECIALIZED_GAPS: dict[str, tuple[str, ...]] = {
    "clickhouse": ("clickhouse",),
    "dbt": ("dbt",),
    "airflow": ("airflow", "dagster"),
    "big_data": ("spark", "hadoop", "greenplum"),
    "production_ml": ("mlops", "kubeflow", "feature store", "production machine learning", "mlflow", "clearml", "triton"),
    "backend_development": ("fastapi", "django", "flask", "backend developer"),
    "uml": ("uml",),
    "deep_1c": ("1с:erp", "1c:erp", "1с:зуп", "1c:зуп", "1с:ух", "1c:ух"),
    "performance_marketing": ("appsflyer", "appmetrica", "яндекс.директ", "cpa-сет", "cpa traffic"),
    "infrastructure": ("kubernetes", "kafka", "ci/cd", "devops"),
}

_ANALYST = ("аналитик", "analyst", "аналитика", "analytics", "бизнес-аналит", "business analyst", "product analyst", "продуктов аналит", "bi analyst", "data analyst", "pricing analyst", "маркетингов аналит")
_PROJECT = ("project manager", "project lead", "руководител проект", "менеджер проект", "управление проект")
_LEAD = ("head of", "lead", "лид", "руководител", "директор", "начальник", "chief", "vp ", "vice president", "manager", "менеджер")
_ROLE_CONTEXT = ("data", "аналит", "ai", "ии", "pricing", "ценообраз", "автоматизац", "crm", "цифров", "bi", "продукт", "dwh", "llm", "коммерческ аналит")
_ENGINEERING = ("data engineer", "data scientist", "ml engineer", "ml-разработ", "разработчик", "developer", "инженер")


def _role_score(title: str, text: str) -> float:
    title = _norm(title)
    text = _norm(text)
    # First reject job families that are outside the candidate's target roles.
    if _has(title, ("soc analyst", "аналитик soc", "qa engineer", "qa lead", "quality assurance",
                    "developer", "разработчик", "инженер", "devops", "system administrator",
                    "системный администратор", "tech lead", "технический директор разработки")):
        return 15.0
    if _has(title, ("маркетолог", "marketing manager", "head of marketing", "seo", "smm",
                    "traffic manager", "head of traffic", "контент-продюсер", "бренд-директор",
                    "affiliate manager", "media buyer", "performance marketer")) and not _has(
            title, ("marketing analyst", "маркетинговый аналитик", "аналитик маркетинга")):
        return 20.0
    if _has(title, ("коммерческий директор", "commercial director", "директор по продажам")):
        return 35.0

    if _has(title, ("аналитик 1с", "аналитик-консультант 1с", "ведущий аналитик 1с")):
        return 55.0
    if _has(title, ("системный аналитик", "system analyst")):
        return 68.0
    if _has(title, ("аналитик", "analyst", "analytics", "аналитика", "data analyst",
                    "business analyst", "bi analyst", "product analyst", "pricing analyst")):
        if _has(title, ("младший", "junior", "ученик", "стажер", "стажёр")):
            return 45.0
        if _has(title, ("senior", "ведущий", "главный", "lead", "лид", "старший")):
            return 90.0
        return 84.0

    project_role = _has(title, ("project manager", "project lead", "руководитель проектов",
                                "руководитель проект", "менеджер проектов", "it project manager",
                                "программный менеджер"))
    project_context = _has(text[:5000], ("ai/ml", "ai project", "ai-продукт", "llm", "rag",
                                         "ocr", "автоматизац", "аналитик данных", "data analytics",
                                         "цифровая трансформац", "crm analytics", "pricing",
                                         "bi-аналит", "аналитическ платформ"))
    if project_role:
        return 86.0 if project_context else 62.0

    product_role = _has(title, ("product manager", "менеджер продукта", "product owner",
                                "владелец продукта", "руководитель продукта"))
    product_context = _has(text[:5000], ("product analytics", "продуктовая аналитика",
                                         "метрики продукта", "a/b-тест", "юнит-эконом",
                                         "ценообраз", "pricing", "ai-продукт", "llm",
                                         "автоматизац", "data product"))
    if product_role:
        return 86.0 if product_context else 62.0

    if _has(title, ("head of ai", "руководитель ai", "дирекция по искусственному интеллекту",
                    "head of data", "head of analytics", "руководитель аналитики",
                    "bi lead", "руководитель bi", "руководитель автоматизации",
                    "digital transformation", "цифровая трансформация")):
        return 88.0

    if _has(title, ("руководитель", "директор", "head of", "lead", "chief", "vp", "менеджер")):
        return 35.0
    return 20.0


def _hard_skills_score(text: str) -> tuple[float, list[str], list[str], list[str]]:
    candidate_groups = list(_CANDIDATE_SKILLS.keys())
    vacancy_groups = [name for name, terms in _CANDIDATE_SKILLS.items() if _has(text, terms)]
    markers = ("требуется", "необходим", "обязательн", "опыт работы с", "опыт использования",
               "уверенное знание", "знание ", "must have", "required", "proficient", "strong knowledge")
    explicit_requirements = _has(text, markers)
    required_groups = vacancy_groups if explicit_requirements else []
    matched = [name for name in required_groups if name in candidate_groups]
    gaps = [name for name, terms in _SPECIALIZED_GAPS.items()
            if explicit_requirements and _has(text, terms)]
    if required_groups:
        coverage = 100.0 * len(matched) / len(required_groups)
    else:
        coverage = 65.0
    penalty = min(70.0, len(gaps) * 20.0)
    return max(0.0, round(coverage - penalty, 2)), matched, gaps, required_groups


def _domain_score(text: str) -> float:
    groups = {
        "analytics_data": ("аналитик", "аналитика", "analytics", "data analyst", "bi", "dwh"),
        "pricing_commercial": ("pricing", "ценообраз", "маржин", "коммерческ аналит", "промоэффектив", "выручк"),
        "horeca_b2b": ("horeca", "ho-re-ca", "ресторан", "общественн питан", "b2b"),
        "crm_customer": ("crm", "customer experience", "клиентск опыт", "контактн центр", "cx"),
        "product_ai_automation": ("продуктов аналит", "product analyst", "product analytics", "ai", "ии", "llm", "автоматизац", "цифров трансформац"),
    }
    hits = sum(1 for terms in groups.values() if _has(text, terms))
    return min(100.0, 35.0 + hits * 15.0) if hits else 20.0


def _management_score(title: str, text: str) -> float:
    leadership = _has(title, _LEAD)
    people = _has(text, ("управление команд", "руководство команд", "в подчинении", "развитие сотрудников", "наставнич", "матричн управлен"))
    project = _has(text, ("управление проект", "ведение проекта", "руководство проект", "project management", "roadmap", "бюджет проекта"))
    if leadership and people:
        return 95.0
    if leadership and project:
        return 85.0
    if leadership:
        return 65.0
    if people or project:
        return 60.0
    if _has(title, _ANALYST) or _has(title, ("senior", "ведущ", "старш")):
        return 55.0
    return 25.0


def score(vacancy: dict[str, Any], criteria: dict[str, Any], eligibility_meta: dict[str, Any]) -> dict[str, Any]:
    title = _norm(vacancy.get("title"))
    text = " ".join(_norm(vacancy.get(k)) for k in ("title", "description", "company", "location_raw", "html_text"))
    candidate = criteria.get("candidate", {})
    salary_min = eligibility_meta.get("salary_min_rub")
    salary_max = eligibility_meta.get("salary_max_rub")
    floor = int(candidate.get("salary_floor_rub", 180000))
    target = int(candidate.get("salary_target_rub", 200000))
    ceiling = int(candidate.get("salary_reference_ceiling_rub", 250000))
    if salary_min is None and salary_max is None:
        salary_points = 65.0
    elif salary_min is not None and salary_min >= target:
        salary_points = 100.0 if salary_min <= ceiling else 90.0
    elif salary_min is not None and salary_min >= floor and (salary_max or salary_min) >= target:
        salary_points = 90.0
    elif salary_min is not None and salary_min >= floor:
        salary_points = 80.0
    elif salary_min is None and salary_max is not None and salary_max >= floor:
        salary_points = 65.0
    else:
        salary_points = 50.0

    hard_points, matched, gaps, required = _hard_skills_score(text)
    blocks = {
        "hard_skills": hard_points,
        "domain": _domain_score(text),
        "role_level": _role_score(title, text),
        "management": _management_score(title, text),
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
            "candidate_skill_groups": candidate_groups_for_evidence(),
            "matched_skill_groups": matched,
            "required_skill_groups_detected": required,
            "specialized_skill_gaps": gaps,
        },
        "recommendation": category,
    }


def candidate_groups_for_evidence() -> list[str]:
    return list(_CANDIDATE_SKILLS.keys())
