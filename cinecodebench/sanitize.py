"""Blind judge isolation: strict allowlist metadata sanitizer and leak assertions."""
from __future__ import annotations

from typing import Any

# Strictly allowlisted item keys exposed to judge models (Appendix E)
ALLOWED_ITEM_KEYS_COMMON: frozenset[str] = frozenset({"id", "when", "junction", "check", "how"})
ALLOWED_ITEM_KEYS_SEM: frozenset[str] = ALLOWED_ITEM_KEYS_COMMON | frozenset({"group"})

# Authoring and taxonomy fields that must never reach any judge prompt
FORBIDDEN_JUDGE_KEYS: frozenset[str] = frozenset(
    {
        "ref_at",
        "source_id",
        "origin",
        "delta_source",
        "basis",
        "req",
        "family",
        "subtype",
        "fx",
        "transition",
        "match",
        "tier_scope",
        "checklist_version",
        "measured_cuts_s",
        "s3_mode",
        "task_id",
        "pack_id",
    }
)


def sanitize_checklist_items(items: list[dict[str, Any]], dim: str) -> list[dict[str, Any]]:
    """Strip all authoring and taxonomy fields, keeping only blind-judge allowlisted keys.

    Allowlist:
      - ``id``, ``when``, ``check`` (always)
      - ``group`` (``Sem`` only, when present)
      - ``junction`` (when present and non-null)
      - ``how`` (when present and non-null)
    """
    sanitized: list[dict[str, Any]] = []
    for item in items:
        entry: dict[str, Any] = {"id": item["id"]}
        if dim == "Sem" and item.get("group") is not None:
            entry["group"] = item["group"]
        entry["when"] = item.get("when", "")
        if item.get("junction") is not None:
            entry["junction"] = item["junction"]
        entry["check"] = item.get("check", "")
        if item.get("how") is not None:
            entry["how"] = item["how"]
        sanitized.append(entry)

    assert_sanitized_items(sanitized, dim)
    return sanitized


def assert_sanitized_items(items: list[dict[str, Any]], dim: str) -> None:
    """Assert zero leaked authoring or taxonomy fields remain in judge-facing items."""
    allowed = ALLOWED_ITEM_KEYS_SEM if dim == "Sem" else ALLOWED_ITEM_KEYS_COMMON
    for idx, item in enumerate(items):
        keys = set(item.keys())
        forbidden = keys & FORBIDDEN_JUDGE_KEYS
        if forbidden:
            raise AssertionError(f"Leaked forbidden metadata in {dim} item #{idx}: {sorted(forbidden)}")
        extra = keys - allowed
        if extra:
            raise AssertionError(f"Unexpected non-allowlisted keys in {dim} item #{idx}: {sorted(extra)}")
        if not item.get("id") or not str(item.get("check", "")).strip():
            raise AssertionError(f"Missing required id/check in {dim} item #{idx}")
