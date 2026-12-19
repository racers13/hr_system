from __future__ import annotations

import argparse
import csv
import json
import re
import html as html_lib
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from src.collectors.html import HtmlClient
from src.parsers.html import parse_detail
from src.filters.eligibility import evaluate
from src.scoring.score import score


def load_inputs(path: Path) -> list[dict]:
    rows = []
    for line_no, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "|" in line:
            title, url = line.split("|", 1)
            title, url = title.strip(), url.strip()
        else:
            title, url = "", line
        if not url.startswith(("https://", "http://")):
            raise ValueError(f"Строка {line_no}: ожидалась абсолютная ссылка: {url}")
        rows.append({"input_index": len(rows) + 1, "source_line": line_no, "input_title": title, "url": url})
    return rows


def _header_value(text: str, label: str, stop_labels: tuple[str, ...]) -> str | None:
    start = re.search(label, text, flags=re.IGNORECASE)
    if not start:
        return None
    tail = text[start.end():]
    stops = [re.search(pattern, tail, flags=re.IGNORECASE) for pattern in stop_labels]
    stops = [m.start() for m in stops if m]
    value = tail[:min(stops)] if stops else tail[:180]
    value = re.sub(r"\s+", " ", value).strip(" :|·")
    return value or None


def _extract_card_metadata(vacancy: dict) -> dict:
    text = html_lib.unescape(str(vacancy.get("html_text") or ""))
    header = text[:3500]
    exp = _header_value(header, r"Опыт работы\s*:?", (
        r"Тип занятости", r"График\s*:", r"Формат работы\s*:", r"Оформление\s*:",
    ))
    salary = vacancy.get("salary_raw")
    if salary is None:
        salary_text = _header_value(header, r"Уровень дохода", (
            r"Опыт работы", r"Тип занятости", r"Оформление", r"График\s*:", r"Формат работы",
        ))
        if salary_text and not re.search(r"не указан|не указана", salary_text, flags=re.IGNORECASE):
            salary = salary_text
    fmt_text = _header_value(header, r"Формат работы\s*:?", (
        r"Сейчас эту вакансию смотрят", r"Откликнуться", r"Где предстоит работать",
        r"Вакансия опубликована",
    ))
    return {
        "experience_raw": exp or vacancy.get("experience_raw"),
        "salary_raw": salary,
        "work_format_raw": fmt_text,
        "header_text": header,
    }


def _format_from_header(raw: str | None) -> str | None:
    if not raw:
        return None
    low = raw.lower().replace("ё", "е")
    if "удален" in low or "дистанцион" in low or "remote" in low:
        return "remote"
    if "гибрид" in low or "hybrid" in low:
        return "hybrid"
    if "на месте работодателя" in low or "офис" in low or "office" in low:
        return "office"
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description="Manual vacancy URL analysis; no vacancy is filtered out.")
    ap.add_argument("--input", default="data/manual_urls.txt")
    ap.add_argument("--config", default="config/settings.yml")
    ap.add_argument("--delay", type=float, default=0.5)
    args = ap.parse_args()

    settings = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    criteria = yaml.safe_load(Path(settings["criteria_file"]).read_text(encoding="utf-8"))
    inputs = load_inputs(Path(args.input))
    client = HtmlClient(settings["user_agent"], min(int(settings.get("timeout_seconds", 20)), 8), 0)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path("data/manual_runs") / stamp
    out_dir.mkdir(parents=True, exist_ok=True)
    cache: dict[str, dict] = {}
    first_index_by_id: dict[str, int] = {}
    rows: list[dict] = []
    stats = {"mode": "manual_urls_no_filter", "started_at": datetime.now(timezone.utc).isoformat(),
             "input_count": len(inputs), "unique_vacancies": 0, "duplicates": 0,
             "details_requested": 0, "details_fetched": 0, "failed": 0,
             "filters_applied": False, "automatic_workflows_modified": False, "errors": []}

    for item in inputs:
        url = item["url"]
        parts = urlsplit(url)
        vacancy_id = parts.path.rstrip("/").split("/")[-1]
        key = f"{parts.netloc.lower()}:{vacancy_id}"
        duplicate_of = first_index_by_id.get(key)
        if duplicate_of is None:
            first_index_by_id[key] = item["input_index"]
        if key not in cache:
            stats["details_requested"] += 1
            fetched = client.get(url, delay=args.delay)
            if fetched.error or fetched.blocked or fetched.status_code is None:
                cache[key] = {"_error": fetched.error or "blocked_or_unavailable", "_status": fetched.status_code}
            else:
                stats["details_fetched"] += 1
                cache[key] = parse_detail(fetched.html, url)
        detail = dict(cache[key])
        row = {**item, "vacancy_id": vacancy_id, "duplicate_of_input_index": duplicate_of or ""}
        if detail.get("_error"):
            stats["failed"] += 1
            row.update({"status": "not_fetched", "error": detail["_error"], "http_status": detail.get("_status")})
            row["title"] = item["input_title"] or f"Вакансия {vacancy_id}"
            row["score"] = None
            row["recommendation"] = "не оценена: карточка не получена"
            rows.append(row)
            stats["errors"].append({"input_index": item["input_index"], "url": url, "error": detail["_error"]})
            continue

        vacancy = {**detail, "url": url}
        vacancy["title"] = html_lib.unescape(str(vacancy.get("title") or item["input_title"] or f"Вакансия {vacancy_id}"))
        vacancy["company"] = html_lib.unescape(str(vacancy.get("company") or ""))
        vacancy["description"] = html_lib.unescape(str(vacancy.get("description") or ""))
        vacancy.update(_extract_card_metadata(vacancy))
        # Salary and experience are extracted from the card header when JSON-LD is incomplete.
        _, _, meta = evaluate(vacancy, criteria, check_format=False)
        exp_text = str(vacancy.get("experience_raw") or "")
        exp_range = re.search(r"(\d+)\s*[-–—]\s*(\d+)", exp_text)
        exp_more = re.search(r"более\s+(\d+)", exp_text, flags=re.IGNORECASE)
        exp_from = re.search(r"от\s+(\d+)", exp_text, flags=re.IGNORECASE)
        if exp_range:
            meta["experience_min_years"] = int(exp_range.group(1))
        elif exp_more:
            meta["experience_min_years"] = int(exp_more.group(1)) + 1
        elif exp_from:
            meta["experience_min_years"] = int(exp_from.group(1))
        fmt = _format_from_header(vacancy.get("work_format_raw"))
        meta["work_format"] = fmt
        meta["work_format_evidence"] = "card_header" if fmt else "not_found_in_card"
        scored = score(vacancy, criteria, meta)
        row.update(vacancy)
        row.update(meta)
        row.update(scored)
        row.update({"status": "fetched", "filters_applied": False,
                    "duplicate_of_input_index": duplicate_of or ""})
        rows.append(row)

    stats["unique_vacancies"] = len(first_index_by_id)
    stats["duplicates"] = len(inputs) - len(first_index_by_id)
    stats["finished_at"] = datetime.now(timezone.utc).isoformat()
    (out_dir / "vacancies.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    (out_dir / "run_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["input_index", "vacancy_id", "title", "company", "score", "recommendation", "salary_raw",
              "experience_raw", "experience_min_years", "work_format", "work_format_raw", "location_raw", "matched_skill_groups",
              "specialized_skill_gaps", "description", "url", "status", "error", "duplicate_of_input_index"]
    with (out_dir / "vacancies.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            evidence = row.get("score_evidence") or {}
            writer.writerow({**row, "matched_skill_groups": "; ".join(evidence.get("matched_skill_groups", [])),
                             "specialized_skill_gaps": "; ".join(evidence.get("specialized_skill_gaps", []))})
    print(f"MANUAL MODE | input={len(inputs)} | unique={stats['unique_vacancies']} | duplicates={stats['duplicates']} | fetched={stats['details_fetched']}/{stats['details_requested']} | failed={stats['failed']} | filters=OFF | output={out_dir}")


if __name__ == "__main__":
    main()
