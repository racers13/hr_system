from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin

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


def parse_listing(html: str, base_url: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "lxml")
    records: dict[str, dict[str, Any]] = {}

    # Generic anchor extraction first; source-specific selectors can be added
    # without changing the collector contract.
    for anchor in soup.select('a[href]'):
        href = urljoin(base_url, anchor.get("href", ""))
        title = _text(anchor)
        if not title or len(title) < 3:
            continue
        if not re.search(r"/vacancy/|/job/|/jobs?/", href, re.I):
            continue
        key = href.split("?")[0].rstrip("/")
        records[key] = {"url": key, "title": title, "source_url": base_url}

    # JSON-LD may expose JobPosting objects not linked through obvious selectors.
    for item in _jsonld_objects(soup):
        if item.get("@type") not in ("JobPosting", ["JobPosting"]):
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


def parse_detail(html: str, url: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "lxml")
    data: dict[str, Any] = {"url": url}
    for item in _jsonld_objects(soup):
        if item.get("@type") in ("JobPosting", ["JobPosting"]):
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
    elif soup.select_one('[data-qa*="vacancy-response-link"], [data-qa*="vacancy-response-button"]'):
        data["active_status"] = "active"
    elif data.get("valid_through"):
        try:
            from datetime import datetime, timezone
            deadline = datetime.fromisoformat(str(data["valid_through"]).replace("Z", "+00:00"))
            if deadline.tzinfo is None:
                deadline = deadline.replace(tzinfo=timezone.utc)
            data["active_status"] = "active" if deadline > datetime.now(timezone.utc) else "inactive"
        except (TypeError, ValueError):
            data["active_status"] = "unknown"
    else:
        data["active_status"] = "unknown"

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
    data["geo_constraints"] = data["geo_constraints"][:10]
    return data
