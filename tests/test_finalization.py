from src.filters.eligibility import evaluate, parse_salary_rub
from src.scoring.score import score
from src.finalize_catalog import extract_experience, extract_salary


def _criteria():
    return {
        "candidate": {
            "salary_floor_rub": 180000, "salary_target_rub": 200000,
            "allow_salary_unspecified": True, "allowed_formats": ["remote", "hybrid"],
            "require_confirmed_active": True, "maximum_experience_years": 6,
            "minimum_experience_years": 3,
        },
        "weights": {
            "hard_skills": .30, "domain": .15, "role_level": .20,
            "management": .15, "salary": .10, "format_conditions": .10,
        },
        "thresholds": {"primary": 75, "secondary": 60},
    }


def test_salary_range_180_to_250_is_eligible():
    criteria = _criteria()
    vacancy = {"salary_raw": "от 180 000 до 250 000 ₽ на руки", "active_status": "active", "description": "Удаленная работа", "title": "BI Analyst"}
    ok, reasons, meta = evaluate(vacancy, criteria, source_format="remote")
    assert ok, reasons
    assert meta["salary_min_rub"] == 180000 and meta["salary_max_rub"] == 250000


def test_salary_below_180_is_rejected():
    criteria = _criteria()
    vacancy = {"salary_raw": "от 170 000 до 179 000 руб.", "active_status": "active", "description": "Удаленная работа"}
    ok, reasons, _ = evaluate(vacancy, criteria, source_format="remote")
    assert not ok and "salary_below_floor" in reasons


def test_salary_unspecified_is_allowed_and_not_scored_as_full_match():
    criteria = _criteria()
    vacancy = {"salary_raw": None, "active_status": "active", "description": "Удаленная работа"}
    ok, _, meta = evaluate(vacancy, criteria, source_format="remote")
    assert ok and score(vacancy, criteria, meta)["score_blocks"]["salary"] == 70.0


def test_salary_parser_handles_ranged_salary():
    assert parse_salary_rub("180 000 – 250 000 ₽") == (180000, 250000)


def test_extract_visible_experience_and_salary():
    assert extract_experience("Опыт работы: от 3 до 6 лет") == "Опыт работы: от 3 до 6 лет"
    assert extract_salary("Зарплата от 180 000 до 250 000 ₽ на руки") == "от 180 000 до 250 000 ₽ на руки"


def test_search_filter_is_fallback_but_explicit_office_is_rejected():
    criteria = _criteria()
    vacancy = {"active_status": "active", "description": "Офисный формат работы"}
    ok, reasons, _ = evaluate(vacancy, criteria, source_format="remote")
    assert not ok and "work_format_office" in reasons


def test_senior_product_analyst_reaches_secondary_or_primary():
    criteria = _criteria()
    vacancy = {
        "title": "Senior Product Analyst",
        "description": "SQL, Python, Power BI, A/B tests, forecasting, CRM analytics, pricing and product metrics. Remote role.",
    }
    _, _, meta = evaluate(vacancy, criteria, source_format="remote")
    result = score(vacancy, criteria, meta)
    assert result["score"] >= 75
    assert result["recommendation"] == "primary"


def test_data_engineer_with_unclaimed_stack_is_not_top_recommendation():
    criteria = _criteria()
    vacancy = {
        "title": "Senior Data Engineer / DWH",
        "description": "SQL, Python, ClickHouse, dbt, Airflow, Spark, Hadoop, DWH and ETL. Remote role.",
    }
    _, _, meta = evaluate(vacancy, criteria, source_format="remote")
    result = score(vacancy, criteria, meta)
    assert result["score"] < 60
    assert len(result["score_evidence"]["specialized_skill_gaps"]) >= 3


def test_non_rub_salary_is_not_mistaken_for_rubles():
    assert parse_salary_rub({"currency": "KZT", "value": {"minValue": 1100000, "maxValue": 1700000}}) == (None, None)
