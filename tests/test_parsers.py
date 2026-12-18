from src.parsers.html import parse_listing, parse_detail, _hirehi_vacancy_url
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


def test_hirehi_url_shape():
    assert _hirehi_vacancy_url("https://hirehi.ru/management/product-manager-for-last-mile-delivery-400704")
    assert not _hirehi_vacancy_url("https://hirehi.ru/?page=2")
    assert not _hirehi_vacancy_url("https://hirehi.ru/blog/article-123")


def test_hirehi_listing_cards_are_found():
    html = '<a href="/management/product-manager-for-last-mile-delivery-400704">Fleetlery сегодня product manager for last-mile delivery</a>'
    rows = parse_listing(html, "https://hirehi.ru/")
    assert len(rows) == 1
    assert rows[0]["url"].endswith("/400704")


def test_hirehi_detail_extracts_fields():
    html = """
    <html><body>
      <a href="/company/fleetlery">Fleetlery</a>
      <h1>Product manager for last-mile delivery</h1>
      <div>грейд</div><div>senior</div>
      <div>формат</div><div>офис Берлин</div>
      <div>страна</div><div>Германия</div>
      <div>опубликована</div><div>сегодня</div>
      <div>зарплата</div><div>не указана</div>
      <button>Отклик</button>
      <h2>описание</h2><p>Digital products and software development initiatives.</p>
      <h2>задачи</h2><ul><li>Define product roadmaps.</li></ul>
      <h2>требования</h2><ul><li>At least 3 years of professional experience.</li></ul>
      <h2>условия</h2><ul><li>Attractive compensation package.</li></ul>
    </body></html>
    """
    item = parse_detail(html, "https://hirehi.ru/management/product-manager-400704")
    assert item["title"] == "Product manager for last-mile delivery"
    assert item["company"] == "Fleetlery"
    assert item["work_format_raw"] == "офис Берлин"
    assert item["country_raw"] == "Германия"
    assert item["date_posted"] == "сегодня"
    assert item["salary_raw"] == "не указана"
    assert item["active_status"] == "active"
    assert "roadmaps" in item["description"]
