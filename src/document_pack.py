from __future__ import annotations

import argparse
import csv
import json
import os
import re
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

SCORE_FIELDS = ("score", "match_score", "fit_score", "match_percentage", "overall_score")
ID_FIELDS = ("vacancy_id", "id", "vacancyId")
URL_FIELDS = ("url", "vacancy_url", "link")
TITLE_FIELDS = ("title", "name", "vacancy_title", "position")
COMPANY_FIELDS = ("company", "employer", "company_name")
THRESHOLD = 75.0


def first_value(item: dict[str, Any], keys: tuple[str, ...], default: Any = "") -> Any:
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return default


def normalize_score(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        score = float(str(value).strip().replace("%", "").replace(",", "."))
    except (TypeError, ValueError):
        return None
    return score if 0 <= score <= 100 else None


def load_vacancies(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            for key in ("vacancies", "items", "results", "data"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
            else:
                data = [data]
        if not isinstance(data, list):
            raise ValueError("JSON must contain a list of vacancy objects")
        return [row for row in data if isinstance(row, dict)]
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))
    raise ValueError("Input must be .json or .csv")


def select_qualifying(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    selected: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        score = normalize_score(first_value(row, SCORE_FIELDS))
        vacancy_id = str(first_value(row, ID_FIELDS)).strip()
        url = str(first_value(row, URL_FIELDS)).strip()
        key = vacancy_id or url
        if not key:
            skipped.append({"reason": "missing_vacancy_id_and_url"})
            continue
        if key in seen:
            skipped.append({"vacancy_id": vacancy_id, "url": url, "reason": "duplicate"})
            continue
        seen.add(key)
        if score is None:
            skipped.append({"vacancy_id": vacancy_id, "url": url, "reason": "missing_or_invalid_score"})
            continue
        if score <= THRESHOLD:
            skipped.append({"vacancy_id": vacancy_id, "url": url, "score": score, "reason": "score_not_above_threshold"})
            continue
        row = dict(row)
        row["_normalized_score"] = score
        selected.append(row)
    return selected, skipped


def safe_name(value: Any, fallback: str) -> str:
    text = re.sub(r"[^A-Za-zА-Яа-яЁё0-9._-]+", "_", str(value or "").strip())
    text = re.sub(r"_+", "_", text).strip("._-")
    return (text[:70] or fallback)


def vacancy_context(row: dict[str, Any]) -> str:
    preferred = (
        "vacancy_id", "title", "name", "vacancy_title", "position", "company",
        "employer", "company_name", "url", "vacancy_url", "salary", "salary_raw",
        "experience", "experience_raw", "description", "snippet", "requirements",
        "responsibilities", "skills", "work_format", "search_formats", "location",
        "score", "match_score", "fit_score", "match_percentage", "overall_score",
        "score_breakdown", "match_reasons", "risks",
    )
    data = {key: row[key] for key in preferred if key in row and not key.startswith("_")}
    if not any(k in data for k in ("description", "requirements", "responsibilities", "snippet")):
        data["warning"] = "Vacancy description is not present in source artifact; do not infer missing requirements."
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


def generate_documents(row: dict[str, Any], resume: str) -> tuple[str, str]:
    api_key = os.environ["OPENAI_API_KEY"]
    base_url = os.environ["OPENAI_BASE_URL"].rstrip("/")
    model = os.environ["OPENAI_MODEL"]
    endpoint = base_url if base_url.endswith("/chat/completions") else base_url + "/chat/completions"
    prompt = f"""
You are preparing truthful job-application documents in Russian.
Return ONLY a JSON object with exactly two string keys: resume_md and cover_letter_md.
The vacancy score is {row["_normalized_score"]:.1f}/100. It is an internal fit estimate, not a fact to put in the documents.

BASE RESUME (the only source of candidate facts):
<BASE_RESUME>
{resume}
</BASE_RESUME>

VACANCY DATA:
<VACANCY>
{vacancy_context(row)}
</VACANCY>

Rules:
1. Tailor the resume to this vacancy: prioritize relevant real experience, skills and quantified achievements.
2. Do not invent or upgrade experience, employers, job titles, dates, education, certifications, tools, responsibilities, team size or metrics.
3. Do not turn a vacancy requirement into a candidate skill unless it is explicitly supported by the base resume.
4. Preserve all factual figures and their meaning. Do not create a new metric by recalculating or extrapolating.
5. Where a requirement is not evidenced, omit it or transparently frame it as an area for development; never claim proficiency.
6. Keep the resume concise, ATS-readable, in Markdown, with clear headings and bullet points.
7. Write a specific Russian cover letter of about 120–200 words, tied to the employer, role and supported achievements. Avoid generic flattery.
8. Do not include personal data not present in the base resume. Do not add a fabricated recipient name.
9. Return valid JSON only, no markdown fences.
"""
    response = requests.post(
        endpoint,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "Follow the factuality rules strictly. Output valid JSON only."},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=120,
    )
    response.raise_for_status()
    payload = response.json()
    content = payload["choices"][0]["message"]["content"]
    result = json.loads(content)
    resume_md = str(result.get("resume_md", "")).strip()
    letter_md = str(result.get("cover_letter_md", "")).strip()
    if len(resume_md) < 200 or len(letter_md) < 80:
        raise ValueError("Generated document is empty or unexpectedly short")
    return resume_md + "\n", letter_md + "\n"


def send_email(files: list[Path], manifest: dict[str, Any]) -> None:
    required = ("MAIL_TO", "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD")
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise RuntimeError("Missing mail configuration secrets: " + ", ".join(missing))
    message = EmailMessage()
    message["Subject"] = f"Подготовлены резюме и сопроводительные письма: {len(manifest['documents'])} ваканс."
    message["From"] = os.environ["GMAIL_ADDRESS"]
    message["To"] = os.environ["MAIL_TO"]
    lines = ["Подготовлены индивидуальные документы по вакансиям с оценкой соответствия строго выше 75%.", ""]
    for item in manifest["documents"]:
        lines.append(f"- {item['company']} — {item['title']} — {item['score']:.1f}% — {item['url']}")
    lines += ["", "Файлы приложены в формате Markdown (.md). Проверьте документы перед откликом."]
    message.set_content("\n".join(lines))
    total = 0
    for path in files:
        data = path.read_bytes()
        total += len(data)
        if total > 20 * 1024 * 1024:
            raise RuntimeError("Email attachments exceed the 20 MB safety limit")
        message.add_attachment(data, maintype="text", subtype="markdown", filename=path.name)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as smtp:
        smtp.login(os.environ["GMAIL_ADDRESS"], os.environ["GMAIL_APP_PASSWORD"])
        smtp.send_message(message)


def run(input_path: Path, output_dir: Path) -> dict[str, Any]:
    rows = load_vacancies(input_path)
    selected, skipped = select_qualifying(rows)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {
        "status": "no_qualifying_vacancies" if not selected else "documents_generated",
        "threshold_exclusive": THRESHOLD,
        "input_file": input_path.name,
        "documents": [],
        "skipped": skipped,
    }
    if not selected:
        (output_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return manifest

    resume = os.environ.get("RESUME_PROFILE_MD", "").strip()
    if len(resume) < 300:
        raise RuntimeError("RESUME_PROFILE_MD secret is missing or too short")
    generated: list[Path] = []
    for row in selected:
        resume_md, letter_md = generate_documents(row, resume)
        vid = str(first_value(row, ID_FIELDS, "vacancy"))
        company = safe_name(first_value(row, COMPANY_FIELDS), "company")
        title = str(first_value(row, TITLE_FIELDS, "vacancy"))
        prefix = f"{company}_{safe_name(vid, 'vacancy')}"
        resume_path = output_dir / f"{prefix}_resume.md"
        letter_path = output_dir / f"{prefix}_cover-letter.md"
        resume_path.write_text(resume_md, encoding="utf-8")
        letter_path.write_text(letter_md, encoding="utf-8")
        generated.extend((resume_path, letter_path))
        manifest["documents"].append({
            "vacancy_id": vid,
            "company": str(first_value(row, COMPANY_FIELDS, "Компания не указана")),
            "title": title,
            "url": str(first_value(row, URL_FIELDS)),
            "score": row["_normalized_score"],
            "resume_file": resume_path.name,
            "cover_letter_file": letter_path.name,
        })
    manifest["status"] = "ready_to_email"
    (output_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    send_email(generated, manifest)
    manifest["status"] = "emailed"
    (output_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate tailored Markdown job application documents")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", default=Path("application-documents"), type=Path)
    args = parser.parse_args()
    result = run(args.input, args.output_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"document_pack failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
