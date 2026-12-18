from pathlib import Path

import yaml

from src.title_filter import match_vacancy_title


CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "title_filters.yml"
CONFIG = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def test_russian_analyst_title():
    assert match_vacancy_title("Системный аналитик", CONFIG)[0]


def test_english_analyst_title():
    assert match_vacancy_title("Senior Data Analyst", CONFIG)[0]


def test_pricing_prefix_matches_price_and_pric_variants():
    assert match_vacancy_title("Pricing Manager", CONFIG)[0]
    assert match_vacancy_title("Price Strategy Lead", CONFIG)[0]
    assert match_vacancy_title("Заместитель начальника управления по ценообразованию", CONFIG)[0]


def test_project_manager_titles_match_but_project_sales_do_not():
    assert match_vacancy_title("IT Project Manager", CONFIG)[0]
    assert match_vacancy_title("Руководитель проекта", CONFIG)[0]
    assert match_vacancy_title("Руководитель проектов", CONFIG)[0]
    assert match_vacancy_title("Менеджер проектов", CONFIG)[0]
    assert not match_vacancy_title("Менеджер по проектным продажам", CONFIG)[0]


def test_ceo_cpo_need_relevant_stack_context():
    assert not match_vacancy_title("CEO", CONFIG)[0]
    assert not match_vacancy_title("CPO", CONFIG)[0]
    assert match_vacancy_title("CPO Data Products", CONFIG)[0]
    assert match_vacancy_title("CEO AI Analytics Platform", CONFIG)[0]


def test_unrelated_executive_is_rejected():
    assert not match_vacancy_title("CEO Retail Operations", CONFIG)[0]


def test_junior_and_intern_exclusion():
    assert not match_vacancy_title("Junior Analyst", CONFIG)[0]
    assert not match_vacancy_title("Intern Data Analyst", CONFIG)[0]
    assert not match_vacancy_title("Младший аналитик", CONFIG)[0]


def test_short_tokens_do_not_match_inside_other_words():
    assert not match_vacancy_title("Financial Manager (fashion retail)", CONFIG)[0]
    assert not match_vacancy_title("Оператор call-центра", CONFIG)[0]
    assert not match_vacancy_title("Промоутер страховых продуктов", CONFIG)[0]
    assert not match_vacancy_title("Менеджер по продажам образовательных продуктов", CONFIG)[0]
    assert match_vacancy_title("AI Product Lead", CONFIG)[0]
    assert match_vacancy_title("ML Product Manager", CONFIG)[0]


def test_engineering_project_designer_is_rejected():
    assert not match_vacancy_title("Инженер-проектировщик ВК", CONFIG)[0]
    assert not match_vacancy_title("Ведущий инженер-проектировщик", CONFIG)[0]


def test_relevant_product_roles_are_retained():
    assert match_vacancy_title("Product Manager", CONFIG)[0]
    assert match_vacancy_title("Продуктовый аналитик", CONFIG)[0]
    assert match_vacancy_title("Менеджер по продукту", CONFIG)[0]


def test_relevant_ai_and_product_roles_are_retained():
    assert match_vacancy_title("AI & Technology Transformation Lead", CONFIG)[0]
