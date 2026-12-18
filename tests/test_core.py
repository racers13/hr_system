from src.filters.eligibility import classify_format, parse_salary_rub
from src.storage.output import deduplicate


def test_salary_parser():
    assert parse_salary_rub("от 200 000 до 250 000 руб.") == (200000, 250000)


def test_format_classifier():
    assert classify_format("Удалённая работа") == "remote"
    assert classify_format("Гибридный формат") == "hybrid"
    assert classify_format("Работа в офисе") == "office"


def test_deduplicate_by_hh_id():
    rows = [
        {"url": "https://hh.ru/vacancy/123?from=search", "title": "A"},
        {"url": "https://hh.ru/vacancy/123", "title": "B"},
    ]
    unique, duplicates = deduplicate(rows)
    assert len(unique) == 1
    assert duplicates == 1
