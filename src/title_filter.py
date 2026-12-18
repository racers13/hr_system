from __future__ import annotations

import re
from typing import Any


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").lower().replace("ё", "е")).strip()


def match_vacancy_title(title: str, config: dict[str, Any]) -> tuple[bool, list[str]]:
    """Match titles by broad role keywords; executive titles need stack context."""
    value = _norm(title)
    if not value:
        return False, []
    excluded = [_norm(x) for x in config.get("exclude_any", [])]
    if any(term and term in value for term in excluded):
        return False, []

    matches = [_norm(term) for term in config.get("include_any", []) if _norm(term) in value]
    if matches:
        return True, matches

    executive = [_norm(term) for term in config.get("executive_titles", []) if _norm(term) in value]
    context = [_norm(term) for term in config.get("executive_context", []) if _norm(term) in value]
    if executive and context:
        return True, list(dict.fromkeys(executive + context))
    return False, []
