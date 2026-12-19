from pathlib import Path

import yaml

from src.title_filter import match_vacancy_title


def _config():
    return yaml.safe_load(Path("config/title_filters.yml").read_text(encoding="utf-8"))


def test_sales_titles_are_rejected():
    config = _config()
    titles = [
        "Менеджер по продажам",
        "Руководитель отдела продаж",
        "Региональный менеджер по продажам",
        "Менеджер по развитию бизнеса",
    ]
    for title in titles:
        matched, _ = match_vacancy_title(title, config)
        assert not matched, title


def test_generic_commercial_director_is_rejected_but_analytics_context_is_allowed():
    config = _config()
    assert not match_vacancy_title("Коммерческий директор", config)[0]
    assert match_vacancy_title("Коммерческий директор по аналитике", config)[0]
    assert match_vacancy_title("Коммерческий директор по ценообразованию", config)[0]


def test_generic_client_manager_is_rejected_but_analytical_context_is_allowed():
    config = _config()
    assert not match_vacancy_title("Менеджер по работе с клиентами", config)[0]
    assert match_vacancy_title("Менеджер по работе с клиентами и аналитике", config)[0]
    assert match_vacancy_title("Менеджер по работе с клиентами, CRM и автоматизации", config)[0]
