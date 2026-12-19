from src.merge_registry import merge_registry_data


def test_merge_keeps_finalized_detail_and_adds_new_ids():
    remote = {
        "version": 1,
        "updated_at": "2026-12-19T04:20:00+00:00",
        "vacancies": {
            "1": {
                "status": "detail_fetched",
                "last_seen_at": "2026-12-19T04:10:00+00:00",
                "search_formats": ["remote"],
                "detail": {"title": "Saved full card"},
                "detail_fetched_at": "2026-12-19T04:15:00+00:00",
            }
        },
    }
    generated = {
        "version": 1,
        "updated_at": "2026-12-19T04:25:00+00:00",
        "vacancies": {
            "1": {
                "status": "detail_pending",
                "last_seen_at": "2026-12-19T04:25:00+00:00",
                "search_formats": ["hybrid"],
            },
            "2": {"status": "new_unclassified", "search_formats": ["remote"]},
        },
    }
    result = merge_registry_data(remote, generated)
    assert len(result["vacancies"]) == 2
    assert result["vacancies"]["1"]["status"] == "detail_fetched"
    assert result["vacancies"]["1"]["detail"]["title"] == "Saved full card"
    assert result["vacancies"]["1"]["search_formats"] == ["hybrid", "remote"]
    assert result["vacancies"]["1"]["last_seen_at"] == "2026-12-19T04:25:00+00:00"
    assert result["vacancies"]["2"]["status"] == "new_unclassified"


def test_merge_uses_newer_detail_and_preserves_remote_registry_metadata():
    remote = {"version": 1, "vacancies": {"3": {"status": "detail_pending"}}}
    generated = {
        "version": 2,
        "vacancies": {
            "3": {
                "status": "detail_fetched",
                "detail": {"title": "Fresh"},
                "detail_fetched_at": "2026-12-19T04:30:00+00:00",
            }
        },
    }
    result = merge_registry_data(remote, generated)
    assert result["vacancies"]["3"]["status"] == "detail_fetched"
    assert result["vacancies"]["3"]["detail"]["title"] == "Fresh"
    assert result["version"] == 2


def test_merge_preserves_latest_finalization_timestamp():
    remote = {
        "vacancies": {
            "9": {"status": "detail_fetched", "last_finalized_at": "2026-12-19T04:20:00+00:00"}
        }
    }
    generated = {
        "vacancies": {
            "9": {"status": "detail_fetched", "last_finalized_at": "2026-12-19T04:50:00+00:00"}
        }
    }
    result = merge_registry_data(remote, generated)
    assert result["vacancies"]["9"]["last_finalized_at"] == "2026-12-19T04:50:00+00:00"
