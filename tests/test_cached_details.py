from src.finalize_catalog import _cached_detail


def test_cached_detail_is_used_as_safe_copy():
    entry = {"detail": {"title": "Business Analyst", "description": "SQL and BPMN"}}
    cached = _cached_detail(entry)
    assert cached == entry["detail"]
    assert cached is not entry["detail"]
    cached["title"] = "Changed"
    assert entry["detail"]["title"] == "Business Analyst"


def test_missing_cached_detail_returns_none():
    assert _cached_detail({}) is None
    assert _cached_detail({"detail": "not a dict"}) is None
    assert _cached_detail({"detail": {}}) is None
