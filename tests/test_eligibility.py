from src.filters.eligibility import evaluate, parse_salary_rub
import yaml


def criteria():
    return yaml.safe_load(open("config/criteria.yml", encoding="utf-8"))


def test_salary_range():
    assert parse_salary_rub("от 200 000 до 250 000 руб.") == (200000, 250000)


def test_remote_salary_unspecified_is_accepted():
    ok, reasons, meta = evaluate({"title":"Data Lead","description":"Удалённая работа","salary_raw":None}, criteria())
    assert ok
    assert meta["work_format"] == "remote"
