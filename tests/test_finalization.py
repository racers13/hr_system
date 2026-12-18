from src.filters.eligibility import evaluate, parse_salary_rub
from src.scoring.score import score
from src.finalize_catalog import extract_experience, extract_salary


def test_salary_range_180_to_250_is_eligible():
    criteria = {"candidate": {"salary_floor_rub": 180000, "salary_target_rub": 200000, "allow_salary_unspecified": True, "allowed_formats": ["remote", "hybrid"], "require_confirmed_active": True, "maximum_experience_years": 6, "minimum_experience_years": 3}}
    vacancy = {"salary_raw": "от 180 000 до 250 000 ₽ на руки", "active_status": "active", "description": "Удаленная работа", "title": "BI Analyst"}
    ok, reasons, meta = evaluate(vacancy, criteria, source_format="remote")
    assert ok, reasons
    assert meta["salary_min_rub"] == 180000 and meta["salary_max_rub"] == 250000


def test_salary_below_180_is_rejected():
    criteria = {"candidate": {"salary_floor_rub": 180000, "allow_salary_unspecified": True, "allowed_formats": ["remote", "hybrid"], "require_confirmed_active": True}}
    vacancy = {"salary_raw": "от 170 000 до 179 000 руб.", "active_status": "active", "description": "Удаленная работа"}
    ok, reasons, _ = evaluate(vacancy, criteria, source_format="remote")
    assert not ok and "salary_below_floor" in reasons


def test_salary_unspecified_is_allowed_and_not_scored_as_full_match():
    criteria = {"candidate": {"salary_floor_rub": 180000, "salary_target_rub": 200000, "allow_salary_unspecified": True, "allowed_formats": ["remote", "hybrid"], "require_confirmed_active": True}, "weights": {"salary": 0.1}}
    vacancy = {"salary_raw": None, "active_status": "active", "description": "Удаленная работа"}
    ok, _, meta = evaluate(vacancy, criteria, source_format="remote")
    assert ok and score(vacancy, criteria, meta)["score_blocks"]["salary"] == 70.0


def test_salary_parser_handles_ranged_salary():
    assert parse_salary_rub("180 000 – 250 000 ₽") == (180000, 250000)


def test_extract_visible_experience_and_salary():
    assert extract_experience("Опыт работы: от 3 до 6 лет") == "Опыт работы: от 3 до 6 лет"
    assert extract_salary("Зарплата от 180 000 до 250 000 ₽ на руки") == "от 180 000 до 250 000 ₽ на руки"


def test_search_filter_is_fallback_but_explicit_office_is_rejected():
    criteria = {"candidate": {"salary_floor_rub": 180000, "allow_salary_unspecified": True, "allowed_formats": ["remote", "hybrid"], "require_confirmed_active": True}}
    vacancy = {"active_status": "active", "description": "Офисный формат работы"}
    ok, reasons, _ = evaluate(vacancy, criteria, source_format="remote")
    assert not ok and "work_format_office" in reasons
