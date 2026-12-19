from src.filters.eligibility import evaluate, parse_salary_rub
import yaml


def criteria():
    data = yaml.safe_load(open("config/criteria.yml", encoding="utf-8"))
    data["candidate"]["require_confirmed_active"] = False
    return data


def test_salary_range():
    assert parse_salary_rub("от 200 000 до 250 000 руб.") == (200000, 250000)


def test_structured_rub_salary():
    assert parse_salary_rub({"currency": "RUB", "value": {"minValue": 210000, "maxValue": 260000}}) == (210000, 260000)


def test_non_rub_salary_is_not_mistaken_for_rubles():
    assert parse_salary_rub({"currency": "USD", "value": 3000}) == (None, None)


def test_remote_salary_unspecified_is_accepted():
    ok, reasons, meta = evaluate({"active_status": "active", "title": "Data Lead", "description": "Удалённая работа", "salary_raw": None}, criteria())
    assert ok and reasons == []
    assert meta["work_format"] == "remote"


def test_hybrid_and_experience_range():
    ok, reasons, meta = evaluate({
        "active_status": "active", "title": "Руководитель аналитики",
        "description": "Гибридный формат. Опыт работы 3-6 лет.", "salary_raw": "от 200 000 руб.",
    }, criteria())
    assert ok
    assert meta["work_format"] == "hybrid"
    assert meta["experience_min_years"] == 3


def test_office_vacancy_is_rejected():
    ok, reasons, _ = evaluate({"active_status": "active", "title": "Data Lead", "description": "Работа в офисе", "salary_raw": "от 250 000 руб."}, criteria())
    assert not ok and "work_format_office" in reasons


def test_experience_below_minimum_is_rejected():
    ok, reasons, _ = evaluate({"active_status": "active", "title": "Data Lead", "description": "Удалённо. Опыт от 2 лет.", "salary_raw": "от 250 000 руб."}, criteria())
    assert not ok and "experience_below_minimum" in reasons


def test_salary_range_180_to_250_is_accepted():
    ok, reasons, meta = evaluate({"active_status": "active", "title": "Data Lead", "description": "Удалённо", "salary_raw": "от 180 000 до 250 000 руб."}, criteria())
    assert ok and reasons == []
    assert (meta["salary_min_rub"], meta["salary_max_rub"]) == (180000, 250000)


def test_salary_range_starting_below_floor_is_rejected():
    ok, reasons, _ = evaluate({"active_status": "active", "title": "Data Lead", "description": "Удалённо", "salary_raw": "от 170 000 до 250 000 руб."}, criteria())
    assert not ok and "salary_below_floor" in reasons


def test_upper_only_salary_overlaps_floor_is_accepted():
    ok, reasons, meta = evaluate({"active_status": "active", "title": "Data Lead", "description": "Удалённо", "salary_raw": "до 190 000 руб."}, criteria())
    assert ok and reasons == []
    assert meta["salary_min_rub"] is None and meta["salary_max_rub"] == 190000


def test_upper_only_salary_below_floor_is_rejected():
    ok, reasons, _ = evaluate({"active_status": "active", "title": "Data Lead", "description": "Удалённо", "salary_raw": "до 170 000 руб."}, criteria())
    assert not ok and "salary_below_floor" in reasons


def test_unknown_active_status_is_rejected():
    rules = criteria()
    rules["candidate"]["require_confirmed_active"] = True
    ok, reasons, _ = evaluate({"title": "Data Lead", "description": "Удалённая работа", "salary_raw": None, "active_status": "unknown"}, rules)
    assert not ok and "vacancy_status_unconfirmed" in reasons


def test_junior_and_training_roles_are_rejected():
    ok, reasons, _ = evaluate(
        {
            "active_status": "active",
            "title": "Системный аналитик (ученик)",
            "description": "Удалённая работа. Опыт не требуется.",
            "salary_raw": None,
        },
        criteria(),
    )
    assert not ok
    assert "junior_or_training_role" in reasons
