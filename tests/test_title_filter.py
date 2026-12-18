from src.title_filter import match_vacancy_title


CONFIG = {
    "include_any": ["аналитик", "цен", "проект", "analyst", "pric", "project", "data"],
    "executive_titles": ["ceo", "cpo", "head of", "директор"],
    "executive_context": ["analytics", "аналит", "data", "pricing", "цен", "ai", "product", "продукт", "automation"],
    "exclude_any": ["junior analyst", "младший аналитик"],
}


def test_russian_analyst_title():
    assert match_vacancy_title("Системный аналитик", CONFIG)[0]


def test_english_analyst_title():
    assert match_vacancy_title("Senior Data Analyst", CONFIG)[0]


def test_pricing_prefix_matches_price_and_pric_variants():
    assert match_vacancy_title("Pricing Manager", CONFIG)[0]
    assert match_vacancy_title("Price Strategy Lead", CONFIG)[0]


def test_project_titles():
    assert match_vacancy_title("IT Project Manager", CONFIG)[0]
    assert match_vacancy_title("Руководитель проектов", CONFIG)[0]


def test_ceo_cpo_need_relevant_stack_context():
    assert not match_vacancy_title("CEO", CONFIG)[0]
    assert not match_vacancy_title("CPO", CONFIG)[0]
    assert match_vacancy_title("CPO Data Products", CONFIG)[0]
    assert match_vacancy_title("CEO AI Analytics Platform", CONFIG)[0]


def test_unrelated_executive_is_rejected():
    assert not match_vacancy_title("CEO Retail Operations", CONFIG)[0]


def test_junior_exclusion():
    assert not match_vacancy_title("Junior Analyst", CONFIG)[0]
