from src.finalize_catalog import extract_salary


def test_salary_extraction_requires_salary_context_or_currency():
    assert extract_salary("Зарплата от 180 000 до 250 000 ₽ на руки") == "от 180 000 до 250 000 ₽ на руки"
    assert extract_salary("Уровень дохода: до 200 000") == "до 200 000"


def test_salary_extraction_ignores_dates_and_unrelated_numbers():
    assert extract_salary("Опыт работы в компании 2023-2025, проект 2019-2024") is None
    assert extract_salary("Доплата по больничному от 50 до 100 %") is None
    assert extract_salary("Уровень дохода не указан. Опыт работы 3–6 лет") is None


def test_normalize_salary_raw_discards_unrelated_numbers():
    from src.finalize_catalog import normalize_salary_raw

    assert normalize_salary_raw(
        "12207-2010",
        "Уровень дохода не указан. Опыт работы 3–6 лет.",
    ) is None
    assert normalize_salary_raw(
        "до 100 ",
        "Уровень дохода не указан. Доплата по больничному от 50 до 100 %.",
    ) is None
    assert normalize_salary_raw(
        "от 180 000 до 250 000",
        "Уровень дохода: от 180 000 до 250 000.",
    ) == "от 180 000 до 250 000"


def test_salary_is_extracted_when_structured_salary_is_missing():
    from src.finalize_catalog import normalize_salary_raw
    from src.filters.eligibility import evaluate
    import yaml

    raw = normalize_salary_raw(
        None,
        "Программа стажировки. Первая заработная плата от 60 000 RUB до вычета НДФЛ.",
    )
    assert raw is not None
    criteria = yaml.safe_load(open("config/criteria.yml", encoding="utf-8"))
    criteria["candidate"]["require_confirmed_active"] = False
    ok, reasons, meta = evaluate(
        {
            "active_status": "active",
            "title": "Системный аналитик (ученик)",
            "description": "Удалённое обучение.",
            "salary_raw": raw,
        },
        criteria,
    )
    assert not ok
    assert "salary_below_floor" in reasons
    assert meta["salary_min_rub"] == 60000
