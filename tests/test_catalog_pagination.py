from src.catalog_pipeline import has_next_listing_page


def test_hh_pager_with_next_link_is_not_last_page():
    html = '<a data-qa="pager-page" href="?page=0">1</a><a data-qa="pager-next" href="?page=1">next</a>'
    assert has_next_listing_page(html) is True


def test_hh_pager_without_next_link_is_last_page():
    html = '<a data-qa="pager-page" href="?page=19">20</a>'
    assert has_next_listing_page(html) is False


def test_missing_hh_pager_is_unverified():
    assert has_next_listing_page('<html><body>vacancies</body></html>') is None
