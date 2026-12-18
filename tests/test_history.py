import json

from src.storage.history import history_key, update_history


def test_history_tracks_vacancy_between_runs(tmp_path):
    path = tmp_path / "history.json"
    first = {"url": "https://hh.ru/vacancy/123", "title": "Analyst", "company": "ACME"}
    result1 = update_history([first], str(path))
    assert result1["new_scanned"] == 1
    assert first["previously_seen"] is False

    second = {"url": "https://hh.ru/vacancy/123?from=search", "title": "Analyst", "company": "ACME"}
    result2 = update_history([second], str(path))
    assert result2["previously_scanned"] == 1
    assert second["previously_seen"] is True
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["vacancies"]["id:123"]["seen_count"] == 2


def test_history_key_falls_back_to_title_and_company():
    assert history_key({"title": "BI Lead", "company": "ACME"}) == "name:bi lead|acme"
