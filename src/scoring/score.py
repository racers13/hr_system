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
    "bi_reporting": ("datalens", "data lens", "power bi", "powerbi", "дашборд", "отчетност", "визуализац"),
    "data_marts_etl": ("etl", "витрин данных", "data mart", "data marts", "аналитических витрин", "пайплайн"),
    "forecasting_experiments": ("forecast", "прогноз", "временных ряд", "sarima", "arima", "a/b", "ab-тест", "эластичност"),
    "pricing_commercial": ("pricing", "ценообраз", "маржин", "промоэффектив", "коммерческ аналит", "прайс", "p&l"),
    "ai_automation": ("llm", "rag", "ai agent", "ai-агент", "ocr", "нейросет", "интеллектуальн автоматизац", "generative ai"),
    "crm_customer": ("crm", "customer experience", "cx", "контактн центр", "удержан", "отток клиент", "клиентск опыт", "клиентск путь"),
    "bpmn_processes": ("bpmn", "business process model and notation", "моделирование бизнес-процессов"),
    "project_management": ("project management", "управление проектами", "руководство проектами", "project manager", "проектное управление", "координация проектов"),
    "erp_processes": ("sap", "1с", "1c", "erp"),
}

_SPECIALIZED_GAPS: dict[str, tuple[str, ...]] = {
    "clickhouse": ("clickhouse",),
    "bigquery_mysql": ("bigquery", "mysql"),
    "tableau_looker_finebi": ("tableau", "looker studio", "finebi", "fine bi"),
    "dbt": ("dbt",),
    "airflow": ("airflow", "dagster"),
    "big_data": ("spark", "hadoop", "greenplum", "nifi"),
    "production_ml": ("mlops", "kubeflow", "feature store", "production machine learning", "mlflow", "clearml", "triton", "ml lifecycle"),
    "backend_development": ("fastapi", "django", "flask", "backend developer", "full stack", "fullstack", "software engineer", "developer", "разработчик"),
    "uml_erd": ("uml", "erd", "plantuml", "архитектурное моделирование"),
    "deep_1c": ("1с:erp", "1c:erp", "1с:зуп", "1c:зуп", "1с:ух", "1c:ух", "конфигурирование 1с"),
    "performance_marketing": ("appsflyer", "appmetrica", "яндекс.директ", "cpa-сет", "cpa traffic", "google analytics", "gtm", "amplitude"),
    "infrastructure": ("kubernetes", "kafka", "ci/cd", "devops", "helm"),
    "oracle_informatica": ("oracle", "informatica", "odi"),
    "data_vault": ("data vault", "data vault 2.0"),
    "hr_analytics": ("hr analytics", "people analytics", "кадровая аналитика", "аналитика персонала", "workforce analytics"),
    "telecom_network": ("lte", "5g", "ran", "radio access network", "телеком", "сотовой связи", "радиодоступ"),
    "marketplace_ops": ("маркетплейс", "marketplace", "wildberries", "ozon", "seller account", "категорийный менеджмент", "управление ассортиментом"),
    "sales_management": ("управление продажами", "управления продажами", "управлен продаж", "sales management", "sales team", "план продаж", "отдел продаж", "руководство продажами"),
    "adtech": ("adtech", "performance marketing", "affiliate marketing", "influence marketing", "рекламная сеть"),
}

_ANALYST = ("аналитик", "analyst", "аналитика", "analytics", "бизнес-аналит", "business analyst", "product analyst", "продуктов аналит", "bi analyst", "data analyst", "pricing analyst", "маркетингов аналит")
_PROJECT = ("project manager", "project lead", "руководител проект", "менеджер проект", "управление проект")
_LEAD = ("head of", "lead", "лид", "руководител", "директор", "начальник", "chief", "vp ", "vice president", "manager", "менеджер")
_ROLE_CONTEXT = ("data", "аналит", "ai", "ии", "pricing", "ценообраз", "автоматизац", "crm", "цифров", "bi", "продукт", "dwh", "llm", "коммерческ аналит")
_ENGINEERING = ("data engineer", "data scientist", "ml engineer", "ml-разработ", "разработчик", "developer", "инженер")


def _extract_requirements_section(description: str) -> str:
    source = _norm(description)
    starts = (
        "требования", "требования к кандидату", "ожидаем от кандидата",
        "что мы ожидаем", "что важно", "обязательное знание", "обязателен опыт",
        "требуется опыт", "требуется знание", "опыт работы с", "знание",
        "requirements", "required skills", "experience with", "what you bring",
        "what we're looking for", "must have", "your experience",
    )
    ends = (
        "условия", "мы предлагаем", "что предлагаем", "условия работы",
        "обязанности", "задачи", "responsibilities", "what we offer",
        "benefits", "about us", "о компании", "навыки", "skills",
    )
    start_positions = [source.find(marker) for marker in starts if source.find(marker) >= 0]
    if not start_positions:
        return ""
    start = min(start_positions)
    tail = source[start:]
    end_positions = [tail.find(marker, 1) for marker in ends if tail.find(marker, 1) >= 0]
    return tail[:min(end_positions)] if end_positions else tail


def _hard_skills_score(requirements_text: str) -> tuple[float, list[str], list[str], list[str]]:
    if not requirements_text:
        return 55.0, [], [], []
    required_supported = [name for name, terms in _CANDIDATE_SKILLS.items() if _has(requirements_text, terms)]
    missing_specialized = [name for name, terms in _SPECIALIZED_GAPS.items() if _has(requirements_text, terms)]
    required_groups = required_supported + missing_specialized
    if not required_groups:
        return 55.0, [], [], []
    matched = required_supported
    coverage = 100.0 * len(matched) / len(required_groups)
    # A short list of generic requirements is weak evidence of a complete skills match.
    if len(required_groups) == 1:
        coverage = min(coverage, 75.0)
    elif len(required_groups) == 2:
        coverage = min(coverage, 85.0)
    return round(coverage, 2), matched, missing_specialized, required_groups


def _domain_score(text: str) -> float:
    # Industry fit is inferred from employer/title and opening context, not footer noise.
    if _has(text, ("маркетплейс", "marketplace", "wildberries", "ozon", "e-commerce", "ecommerce", "seller account", "товарный аналитик")):
        return 40.0
    if _has(text, ("lte", "5g", "telecom", "телеком", "радиодоступ", "сотовой связи", "мобильная сеть", "radio access")):
        return 25.0
    if _has(text, ("hr analytics", "people analytics", "hr-аналитик", "hr аналитик", "кадровая аналитика", "аналитика персонала", "workforce analytics")):
        return 30.0
    if _has(text, ("beauty", "косметолог", "косметика", "salon", "mental healthcare", "telehealth", "медицинск")):
        return 35.0
    if _has(text, ("fintech", "финтех", "banking", "банковск", "банк", "кредитован", "bnpl", "инвестиционно-банков")):
        return 45.0
    if _has(text, ("adtech", "advertising", "рекламн", "performance marketing", "affiliate", "traffic acquisition", "маркетингов агентств")):
        return 40.0
    if _has(text, ("gaming", "игров", "igaming", "mobile games", "xsolla")):
        return 30.0
    if _has(text, ("construction", "строительств", "real estate", "недвижим", "архитектур")):
        return 45.0
    if _has(text, ("horeca", "ресторан", "общественн питан", "гостиниц", "food service", "hotel", "пищев", "продуктов питания", "food production", "food manufacturing", "beverage")):
        return 95.0
    if _has(text, ("steel", "металлург", "металлопрокат", "евраз", "evraz", "элга", "производств", "manufacturing", "industrial", "промышленн", "mining", "горнодобыва")):
        return 85.0
    if _has(text, ("логистик", "склад", "supply chain", "warehouse", "terminal", "транспортн", "доставка", "distribution")):
        return 75.0
    if _has(text, ("traveltech", "travel tech", "hospitality tech", "туризм", "travel platform")):
        return 75.0
    if _has(text, ("retail", "ритейл", "торговая сеть", "розничная сеть", "electronics", "электроник", "бытовая техника", "consumer electronics", "fmcg")):
        return 60.0
    if _has(text, ("cybersecurity", "кибербезопасн", "информационная безопасность", "security vendor")):
        return 50.0
    if _has(text, ("erp", "sap", "enterprise software", "b2b saas", "business software", "it product", "software", "digital platform", "it company", "it-компания")):
        return 75.0
    if _has(text, ("data analytics", "business intelligence", "product analytics", "ai product", "llm", "аналитик данных", "bi", "social network", "социальная сеть")):
        return 65.0
    if _has(text, ("education", "образован", "edtech", "онлайн-школ")):
        return 55.0
    return 50.0


def _role_score(title: str, text: str) -> float:
    title = _norm(title)
    text = _norm(text)
    if _has(title, ("soc analyst", "аналитик soc", "qa engineer", "qa lead", "quality assurance",
                    "head of qa", "qa manager", "руководитель отдела тестирования",
                    "developer", "разработчик", "engineer", "инженер", "devops", "system administrator",
                    "системный администратор", "tech lead", "технический директор разработки",
                    "full stack", "fullstack", "data engineer", "ml engineer", "software engineer")):
        return 0.0
    if _has(title, ("data scientist", "data science", "senior data scientist")):
        return 10.0
    if _has(title, ("маркетолог", "marketing manager", "head of marketing", "seo", "smm",
                    "traffic manager", "head of traffic", "контент-продюсер", "бренд-директор",
                    "affiliate manager", "media buyer", "performance marketer")) and not _has(
            title, ("marketing analyst", "маркетинговый аналитик", "аналитик маркетинга")):
        return 20.0
    if _has(title, ("hr analyst", "hr-аналитик", "hr аналитик", "ведущий hr-аналитик",
                    "аналитик персонала", "people analyst")):
        return 20.0
    if _has(title, ("lte", "5g", "telecom analyst", "аналитик связи", "аналитик телеком")):
        return 25.0
    if _has(title, ("категорийный менеджер", "marketplace analyst", "аналитик маркетплейсов",
                    "товарный аналитик маркетплейсов")):
        return 45.0
    if _has(title, ("crm-менеджер", "crm менеджер", "crm manager")) and not _has(
            title, ("аналитик", "analyst", "analytics")):
        return 35.0
    if _has(title, ("коммерческий директор", "commercial director", "директор по продажам")):
        return 20.0
    if _has(title, ("it manager", "руководитель отдела информационных технологий", "head of it")) and not _has(
            title, ("data", "analytics", "ai", "automation", "аналит", "автоматизац")):
        return 15.0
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
                                         "цифровая трансформац", "crm", "product metrics",
                                         "метрики продукта", "pricing", "bi-аналит",
                                         "аналитическ платформ", "digital product", "bnpl"))
    if project_role:
        return 86.0 if project_context else 62.0

    product_role = _has(title, ("product manager", "менеджер продукта", "product owner",
                                "владелец продукта", "руководитель продукта", "менеджер по продукту"))
    product_title_context = _has(title, ("ai", "data", "analytics", "аналит", "pricing",
                                         "ценообраз", "crm", "automation", "автоматизац"))
    if product_role:
        return 86.0 if product_title_context else 65.0

    if _has(title, ("business operations manager", "бизнес-операционн", "операционный менеджер")):
        return 68.0 if _has(text[:5000], ("ai", "llm", "автоматизац", "аналитик", "crm")) else 40.0

    if _has(title, ("head of ai", "руководитель ai", "дирекция по искусственному интеллекту",
                    "head of data", "head of analytics", "руководитель аналитики",
                    "bi lead", "руководитель bi", "руководитель автоматизации",
                    "digital transformation", "цифровая трансформация")):
        return 88.0

    if _has(title, ("руководитель", "директор", "head of", "lead", "chief", "vp", "manager", "менеджер")):
        return 35.0
    return 20.0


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

    description_text = _norm(vacancy.get("html_text") or vacancy.get("description") or "")
    requirements_text = _extract_requirements_section(description_text)
    hard_points, matched, gaps, required = _hard_skills_score(requirements_text)
    domain_context = _norm(" ".join([
        str(vacancy.get("title") or ""),
        str(vacancy.get("company") or ""),
        str(vacancy.get("industry") or ""),
        str(vacancy.get("category") or ""),
        str(vacancy.get("description") or vacancy.get("html_text") or "")[:1200],
    ]))
    role_points = _role_score(title, text)
    if _has(title, ("data scientist", "data science", "senior data scientist")):
        hard_points = min(hard_points, 40.0)
    if _has(title, ("engineer", "инженер", "developer", "разработчик", "data engineer", "ml engineer")):
        hard_points = min(hard_points, 30.0)
        role_points = 0.0
    if _has(title, ("коммерческий директор", "commercial director", "директор по продажам")):
        hard_points = min(hard_points, 45.0)
        role_points = min(role_points, 20.0)
    if _has(title, ("it manager", "руководитель отдела информационных технологий", "head of it")) and not _has(
            title, ("data", "analytics", "ai", "automation", "аналит", "автоматизац")):
        hard_points = min(hard_points, 45.0)
        role_points = min(role_points, 15.0)
    if _has(title, ("crm-менеджер", "crm менеджер", "crm manager")) and not _has(
            title, ("аналитик", "analyst", "analytics")):
        hard_points = min(hard_points, 50.0)
        role_points = min(role_points, 35.0)

    ai_leadership_role = _has(title, (
        "head of ai", "head of ml", "руководитель направления ии",
        "руководитель направления искусственного интеллекта", "руководитель ai",
        "директор по искусственному интеллекту",
    ))
    requires_large_ai_team = bool(re.search(
        r"(?:команд\w* от 8|команд\w* 8[-–]10|8[-–]10 человек|team of 8)",
        text,
    ))
    requires_production_ml = _has(text, (
        "mlops", "kubeflow", "feature store", "production machine learning",
        "промышленную эксплуатацию", "ml в продакшн", "ml в production",
    ))
    requires_extended_ml_experience = bool(re.search(
        r"(?:5\\+ лет в ml|5\\+ лет в ии|5 лет в ml|5 лет в ии)",
        text,
    ))
    if ai_leadership_role and (requires_large_ai_team or requires_production_ml or requires_extended_ml_experience):
        # Candidate has AI-agent/automation project exposure, not 5+ years of
        # production ML/MLOps or direct leadership of 8-10 ML specialists.
        hard_points = min(hard_points, 30.0)
        role_points = min(role_points, 35.0)
        blocks_management_cap = 35.0
    else:
        blocks_management_cap = 100.0

    blocks = {
        "hard_skills": hard_points,
        "domain": _domain_score(domain_context),
        "role_level": role_points,
        "management": min(_management_score(title, text), blocks_management_cap),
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
            "requirements_section_found": bool(requirements_text),
        },
        "recommendation": category,
    }


def candidate_groups_for_evidence() -> list[str]:
    return list(_CANDIDATE_SKILLS.keys())
