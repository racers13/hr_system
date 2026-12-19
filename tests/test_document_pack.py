from src.document_pack import normalize_score, select_qualifying


def test_threshold_is_strictly_greater_than_75():
    rows = [
        {"vacancy_id": "1", "score": 75},
        {"vacancy_id": "2", "score": 75.01},
        {"vacancy_id": "3", "score": "82%"},
    ]
    selected, skipped = select_qualifying(rows)
    assert [row["vacancy_id"] for row in selected] == ["2", "3"]
    assert len(skipped) == 1
    assert skipped[0]["reason"] == "score_not_above_threshold"


def test_invalid_or_missing_score_is_not_guessed():
    rows = [
        {"vacancy_id": "1", "score": None},
        {"vacancy_id": "2", "score": "unknown"},
        {"vacancy_id": "3"},
    ]
    selected, skipped = select_qualifying(rows)
    assert selected == []
    assert len(skipped) == 3
    assert all(row["reason"] == "missing_or_invalid_score" for row in skipped)


def test_deduplicates_by_vacancy_id():
    rows = [
        {"vacancy_id": "123", "score": 80, "url": "https://hh.ru/vacancy/123"},
        {"vacancy_id": "123", "score": 90, "url": "https://hh.ru/vacancy/123"},
    ]
    selected, skipped = select_qualifying(rows)
    assert len(selected) == 1
    assert skipped[0]["reason"] == "duplicate"


def test_normalize_score_rejects_fraction_scale_and_bool():
    assert normalize_score("81,5%") == 81.5
    assert normalize_score(True) is None
    assert normalize_score(1.0) == 1.0
    assert normalize_score(101) is None
