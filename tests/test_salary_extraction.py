from src.finalize_catalog import extract_salary


def test_salary_extraction_requires_salary_context_or_currency():
    assert extract_salary("Зарплата от 180 000 до 250 000 ₽ на руки") == "от 180 000 до 250 000 ₽ на руки"
    assert extract_salary("Уровень дохода: до 200 000") == "до 200 000"


def test_salary_extraction_ignores_dates_and_unrelated_numbers():
    assert extract_salary("Опыт работы в компании 2023-2025, проект 2019-2024") is None
    assert extract_salary("Доплата по больничному от 50 до 100 %") is None
    assert extract_salary("Уровень дохода не указан. Опыт работы 3–6 лет") is None
