from __future__ import annotations

import re
from typing import Any


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").lower().replace("ё", "е")).strip()


def _contains(value: str, term: str) -> bool:
    term = _norm(term)
    if not term:
        return False
    # Short or overloaded English terms must be standalone tokens.
    if term in {"ai", "ml", "bi", "data", "product", "project", "crm", "llm"}:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", value))
    return term in value


def match_vacancy_title(title: str, config: dict[str, Any]) -> tuple[bool, list[str]]:
    """Match relevant vacancy titles; executive titles need domain context."""
    value = _norm(title)
    if not value:
        return False, []
    excluded = [_norm(x) for x in config.get("exclude_any", [])]
    if any(term and _contains(value, term) for term in excluded):
        return False, []
    # Broad commercial / client-service titles are excluded unless the title
    # itself identifies an analytical, pricing, AI, or automation function.
    for excluded_title, allowed_context in config.get("exclude_unless_context", {}).items():
        if _contains(value, excluded_title) and not any(_contains(value, term) for term in allowed_context):
            return False, []
    matches = [_norm(term) for term in config.get("include_any", []) if _contains(value, term)]
    if matches:
        return True, matches
    executive = [_norm(term) for term in config.get("executive_titles", []) if _contains(value, term)]
    context = [_norm(term) for term in config.get("executive_context", []) if _contains(value, term)]
    if executive and context:
        return True, list(dict.fromkeys(executive + context))
    return False, []
