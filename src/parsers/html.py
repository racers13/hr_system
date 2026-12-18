from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup


def _text(node) -> str | None:
    if not node:
        return None
    value = " ".join(node.get_text(" ", strip=True).split())
    return value or None


def _jsonld_objects(soup: BeautifulSoup) -> list[dict[str, Any]]:
    found = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            payload = json.loads(script.string or script.get_text())
        except (json.JSONDecodeError, TypeError):
            continue
        nodes = payload if isinstance(payload, list) else [payload]
        for node in nodes:
            if isinstance(node, dict) and node.get("@type"):
                found.append(node)
            if isinstance(node, dict) and isinstance(node.get("@graph"), list):
                found.extend(x for x in node["@graph"] if isinstance(x, dict))
    return found


def _is_hirehi_url(url: str) -> bool:
    return urlsplit(url).netloc.lower().endswith("hirehi.ru")


def _hirehi_vacancy_url(url: str) -> bool:
    parts = urlsplit(url)
    if not parts.netloc.lower().endswith("hirehi.ru"):
        return False
    segments = [x for x in parts.path.split("/") if x]
    reserved = {"blog", "companies", "company", "salary", "game", "candidate", "candidates", "recruiter", "recruiters", "resume", "login", "register", "mcp", "api"}
    return len(segments) == 2 and segments[0].lower() not in reserved and bool(re.search(r"-\d+$", segments[-1]))


def _hirehi_lines(soup: BeautifulSoup) -> list[str]:
    return [x.strip() for x in soup.get_text("\n", strip=True).splitlines() if x.strip()]


def _line_after(lines: list[str], label: str) -> str | None:
    target = label.lower()
    for i, line in enumerate(lines):
        if line.strip().lower().rstrip(":") == target and i + 1 < len(lines):
            return lines[i + 1]
    return None


def _section_text(soup: BeautifulSoup, heading: str) -> str | None:
    target = heading.lower()
    for node in soup.find_all(["h2", "h3", "strong", "b"]):
        if (_text(node) or "").lower().rstrip(":") == target:
            chunks = []
            for sibling in node.find_all_next():
                if sibling.name in {"h2", "h3"}:
                    break
                if sibling.name in {"p", "li"}:
                    value = _text(sibling)
                    if value:
                        chunks.append(value)
            if chunks:
                return " ".join(dict.fromkeys(chunks))
    return None


def parse_listing(html: str, base_url: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "lxml")
    records: dict[str, dict[str, Any]] = {}

    for anchor in soup.select('a[href]'):
        href = urljoin(base_url, anchor.get("href", ""))
        title = _text(anchor)
        is_standard = bool(re.search(r"/vacancy/|/job/|/jobs?/", href, re.I))
        is_hirehi = _is_hirehi_url(href) and _hirehi_vacancy_url(href)
        if not title or len(title) < 3 or not (is_standard or is_hirehi):
            continue
        key = href.split("?")[0].rstrip("/")
        records[key] = {"url": key, "title": title, "source_url": base_url}

    for item in _jsonld_objects(soup):
        kind = item.get("@type")
        if kind != "JobPosting" and not (isinstance(kind, list) and "JobPosting" in kind):
            continue
        url = urljoin(base_url, item.get("url", ""))
        if url:
            key = url.split("?")[0].rstrip("/")
            records.setdefault(key, {
                "url": key,
                "title": item.get("title"),
                "company": (item.get("hiringOrganization") or {}).get("name") if isinstance(item.get("hiringOrganization"), dict) else None,
                "description": item.get("description"),
                "source_url": base_url,
            })
    return list(records.values())


def _parse_hirehi_detail(soup: BeautifulSoup, data: dict[str, Any]) -> None:
    lines = _hirehi_lines(soup)
    data["work_format_raw"] = _line_after(lines, "формат")
    data["country_raw"] = _line_after(lines, "страна")
    data["date_posted"] = _line_after(lines, "опубликована")
    salary = _line_after(lines, "зарплата")
    if salary:
        data["salary_raw"] = salary
    data["location_raw"] = " ".join(x for x in (data.get("work_format_raw"), data.get("country_raw")) if x)

    company_link = soup.select_one('a[href*="company"], a[href*="employer"]')
    if company_link:
        data["company"] = _text(company_link)

    sections = {}
    for key, label in (
        ("description_section", "описание"),
        ("tasks", "задачи"),
        ("requirements", "требования"),
        ("conditions", "условия"),
        ("skills", "навыки"),
    ):
        value = _section_text(soup, label)
        if value:
            sections[key] = value
    data.update(sections)
    if sections:
        data["description"] = " ".join(sections.values())

    experience_text = " ".join((data.get("requirements") or "", data.get("description") or ""))
    match = re.search(r"(?:at least|не менее|от)\s*(\d+)\s*(?:years?|лет|года|год)", experience_text, re.I)
    if match:
        data["experience_raw"] = match.group(0)

    apply_button = False
    for node in soup.find_all(["a", "button"]):
        label = (_text(node) or "").strip().lower()
        if label in {"отклик", "откликнуться"}:
            if node.name == "button" or node.get("href"):
                apply_button = True
                break
    body_text = " ".join(lines).lower().replace("ё", "е")
    closed_markers = ("вакансия закрыта", "вакансия больше не актуальна", "вакансия архивирована", "отклики не принимаются")
    if any(x in body_text for x in closed_markers):
        data["active_status"] = "inactive"
    elif apply_button:
        data["active_status"] = "active"
    else:
        data["active_status"] = "unknown"


def parse_detail(html: str, url: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "lxml")
    data: dict[str, Any] = {"url": url}
    for item in _jsonld_objects(soup):
        kind = item.get("@type")
        if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
            org = item.get("hiringOrganization")
            location = item.get("jobLocation")
            data.update({
                "title": item.get("title"),
                "description": BeautifulSoup(item.get("description", ""), "lxml").get_text(" ", strip=True),
                "company": org.get("name") if isinstance(org, dict) else None,
                "date_posted": item.get("datePosted"),
                "valid_through": item.get("validThrough"),
                "employment_type": item.get("employmentType"),
                "salary_raw": item.get("baseSalary"),
                "location_raw": location,
                "experience_raw": item.get("experienceRequirements"),
            })
            break

    if not data.get("title"):
        data["title"] = _text(soup.select_one("h1"))
    if _is_hirehi_url(url):
        _parse_hirehi_detail(soup, data)
    if not data.get("description"):
        main = soup.select_one("main") or soup.body
        data["description"] = _text(main) if main else _text(soup)
    if not data.get("company"):
        data["company"] = _text(soup.select_one('[data-qa*="vacancy-company"], [class*="company"]'))
    if not data.get("salary_raw"):
        data["salary_raw"] = _text(soup.select_one('[data-qa*="vacancy-salary"], [class*="salary"]'))
    if not data.get("location_raw"):
        data["location_raw"] = _text(soup.select_one('[data-qa*="vacancy-view-location"], [class*="location"]'))
    data["page_title"] = _text(soup.title)
    data["html_text"] = _text(soup)
    searchable_text = " ".join(str(data.get(k) or "") for k in ("description", "html_text", "location_raw"))
    low_text = searchable_text.lower().replace("ё", "е")
    closed_markers = (
        "вакансия закрыта", "вакансия больше не актуальна",
        "работодатель завершил подбор", "вакансия архивирована",
        "отклики на вакансию больше не принимаются",
        "this job is no longer available", "job is closed",
    )
    if any(marker in low_text for marker in closed_markers):
        data["active_status"] = "inactive"
    elif data.get("active_status") == "active":
        pass
    elif soup.select_one('[data-qa*="vacancy-response-link"], [data-qa*="vacancy-response-button"]'):
        data["active_status"] = "active"
    elif data.get("valid_through"):
        try:
            deadline = datetime.fromisoformat(str(data["valid_through"]).replace("Z", "+00:00"))
            if deadline.tzinfo is None:
                deadline = deadline.replace(tzinfo=timezone.utc)
            data["active_status"] = "active" if deadline > datetime.now(timezone.utc) else "inactive"
        except (TypeError, ValueError):
            data["active_status"] = "unknown"
    else:
        data.setdefault("active_status", "unknown")

    geo_patterns = (
        r"[^.!?;]{0,100}(?:только|исключительно)[ ]+(?:для|из|по)[ ]+[^.!?;]{2,100}",
        r"[^.!?;]{0,100}(?:работать|работа)[ ]+из[ ]+[^.!?;]{2,100}",
        r"[^.!?;]{0,100}(?:гражданство|резидентство|часовой пояс)[ ]*[^.!?;]{0,100}",
    )
    data["geo_constraints"] = []
    for pattern in geo_patterns:
        for match in re.finditer(pattern, searchable_text, flags=re.I):
            constraint = " ".join(match.group(0).split()).strip(" -")
            if constraint and constraint not in data["geo_constraints"]:
                data["geo_constraints"].append(constraint)
    if data.get("country_raw"):
        data["geo_constraints"].append("Страна вакансии: " + data["country_raw"])
    data["geo_constraints"] = data["geo_constraints"][:10]
    return data
