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


from datetime import datetime, timedelta, timezone


def test_fresh_cached_detail_can_skip_refetch():
    entry = {
        "detail": {"title": "Business Analyst", "description": "SQL"},
        "detail_fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    assert _cached_detail(entry, max_age_hours=24)["title"] == "Business Analyst"


def test_stale_cached_detail_requires_refetch():
    entry = {
        "detail": {"title": "Business Analyst", "description": "SQL"},
        "detail_fetched_at": (datetime.now(timezone.utc) - timedelta(days=2)).isoformat(),
    }
    assert _cached_detail(entry, max_age_hours=24) is None
