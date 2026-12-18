from urllib.parse import parse_qs, urlsplit

from src.main import build_search_urls


SEED = (
    "https://hh.ru/search/vacancy?hhtmFrom=vacancy_search_list"
    "&hhtmFromLabel=drawer_filter&search_field=name"
    "&search_field=company_name&search_field=description"
    "&enable_snippets=false&hhtmSource=vacancy_search_list"
    "&hhtmSourceLabel=vacancy_search_list&salary=200000"
    "&label=not_from_agency&work_format=REMOTE&items_on_page=100"
    "&search_period=7&L_save_area=true"
)


def test_seed_url_is_preserved_exactly():
    assert build_search_urls([SEED], ["Head of AI"])[0] == SEED


def test_each_direction_expands_to_remote_and_hybrid_without_salary_filter():
    urls = build_search_urls([SEED], ["Head of AI", "руководитель аналитики"])
    assert len(urls) == 5
    generated = [url for url in urls if url != SEED]
    formats = {parse_qs(urlsplit(url).query)["work_format"][0] for url in generated}
    assert formats == {"REMOTE", "HYBRID"}
    for url in generated:
        query = parse_qs(urlsplit(url).query)
        assert "salary" not in query
        assert query["search_period"] == ["14"]
        assert query["items_on_page"] == ["100"]


def test_repeated_search_field_parameters_are_preserved():
    urls = build_search_urls([SEED], ["BI Lead"])
    query = parse_qs(urlsplit(urls[1]).query)
    assert query["search_field"] == ["name", "company_name", "description"]


def test_duplicate_directions_do_not_duplicate_urls():
    urls = build_search_urls([SEED], ["Head of AI", "Head of AI"])
    assert len(urls) == 3
