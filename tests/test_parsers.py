from src.parsers.html import parse_listing, parse_detail
from src.storage.output import deduplicate


def test_generic_listing_anchor():
    html = '<a href="/vacancy/123">Senior Analyst</a>'
    items = parse_listing(html, "https://hh.ru/search/vacancy")
    assert items and items[0]["url"] == "https://hh.ru/vacancy/123"


def test_detail_title_fallback():
    html = "<html><head><title>Role</title></head><body><h1>Data Lead</h1><main>Remote work</main></body></html>"
    item = parse_detail(html, "https://example.test/vacancy/77")
    assert item["title"] == "Data Lead"
    assert item["description"] == "Remote work"


def test_deduplicate_by_vacancy_id():
    rows, count = deduplicate([
        {"url": "https://hh.ru/vacancy/10?from=search", "title": "A"},
        {"url": "https://hh.ru/vacancy/10", "title": "A copy"},
    ])
    assert len(rows) == 1 and count == 1



def test_detail_detects_closed_vacancy():
    item = parse_detail("<html><body><h1>Analyst</h1><main>Вакансия закрыта</main></body></html>", "https://example.test/vacancy/77")
    assert item["active_status"] == "inactive"


def test_detail_detects_apply_action_as_active():
    html = '<html><body><h1>Analyst</h1><button data-qa="vacancy-response-link-top">Откликнуться</button></body></html>'
    item = parse_detail(html, "https://example.test/vacancy/77")
    assert item["active_status"] == "active"


def test_detail_extracts_geo_restrictions():
    html = "<html><body><h1>Analyst</h1><main>Удалённая работа. Работа из России. Только для резидентов РФ.</main></body></html>"
    item = parse_detail(html, "https://example.test/vacancy/77")
    assert item["geo_constraints"]
