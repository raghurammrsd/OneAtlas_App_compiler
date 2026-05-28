from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from typing import Any, Callable, Iterable, TypeVar

T = TypeVar("T")

SYSTEM_COLUMNS = {"id", "created_at", "updated_at", "owner_user_id"}


def normalize_text(value: Any) -> str:
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(value or ""))
    text = text.lower()
    text = re.sub(r"[`\"'’]", "", text)
    text = re.sub(r"[^a-z0-9\s/_-]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def words(value: Any) -> list[str]:
    normalized = normalize_text(value)
    return normalized.split() if normalized else []


def contains_any(text: str, terms: Iterable[str]) -> bool:
    normalized = f" {normalize_text(text)} "
    return any(f" {normalize_text(term)} " in normalized for term in terms)


def includes_term(text: str, term: str) -> bool:
    return f" {normalize_text(term)} " in f" {normalize_text(text)} "


def slugify(value: Any, separator: str = "_") -> str:
    text = normalize_text(value)
    slug = re.sub(r"[^a-z0-9]+", separator, text).strip(separator)
    return slug or "app"


def title_case(value: Any) -> str:
    return " ".join(part.capitalize() for part in slugify(value).split("_"))


def pluralize(value: Any) -> str:
    word = slugify(value)
    if word.endswith("ies"):
        return word
    if word.endswith("y") and not re.search(r"[aeiou]y$", word):
        return f"{word[:-1]}ies"
    if word.endswith("s"):
        return word
    if word.endswith(("x", "ch", "sh")):
        return f"{word}es"
    return f"{word}s"


def singularize(value: Any) -> str:
    word = slugify(value)
    if word.endswith("ies"):
        return f"{word[:-3]}y"
    if word.endswith("ses"):
        return word[:-2]
    if word.endswith("s") and len(word) > 1:
        return word[:-1]
    return word


def stable_hash(value: Any) -> str:
    payload = value if isinstance(value, str) else stable_json(value)
    return "h" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def stable_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def clone(value: T) -> T:
    return deepcopy(value)


def unique_by(items: Iterable[T], key: Callable[[T], str]) -> list[T]:
    seen: set[str] = set()
    output: list[T] = []
    for item in items:
        item_key = key(item)
        if item_key not in seen:
            seen.add(item_key)
            output.append(item)
    return output


def infer_field_type(name: str) -> str:
    field = slugify(name)
    if field == "id" or field.endswith("_id"):
        return "uuid"
    if "email" in field:
        return "email"
    if "url" in field or "link" in field:
        return "url"
    if field.startswith(("is_", "has_")) or "enabled" in field:
        return "boolean"
    if any(token in field for token in ["count", "quantity", "score", "capacity", "position", "percent"]):
        return "integer"
    if any(token in field for token in ["amount", "price", "total", "revenue", "balance"]):
        return "decimal"
    if any(token in field for token in ["date", "time"]) or field.endswith("_at"):
        return "datetime"
    if any(token in field for token in ["status", "type", "role", "plan", "stage", "priority", "category"]):
        return "enum"
    if any(token in field for token in ["description", "notes", "body", "content", "summary"]):
        return "text"
    return "string"


def column(name: str, **overrides: Any) -> dict[str, Any]:
    normalized = slugify(name)
    return {
        "name": normalized,
        "type": overrides.get("type") or infer_field_type(normalized),
        "required": bool(overrides.get("required", False)),
        "unique": bool(overrides.get("unique", False)),
        "references": overrides.get("references"),
        "default": overrides.get("default"),
        "enum": overrides.get("enum"),
    }
