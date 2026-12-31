"""Deterministic PII redaction applied before external LLM calls (Agents 3, 4, 5)."""

from __future__ import annotations

import re
from typing import Any

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# Matches US and international phone numbers (e.g. +1-555-234-5678, (555) 234-5678,
# 555.234.5678, +91 98765 43210) while avoiding ISO dates (2025-01-01) and versions (3.13.7).
PHONE_RE = re.compile(
    r"(?<![\w.])(?:"
    r"\+\d{1,3}[\s.-]?(?:\(\d{1,4}\)[\s.-]?)?\d{2,5}(?:[\s.-]?\d{2,5}){1,3}"
    r"|\(\d{3}\)[\s.-]?\d{3}[\s.-]?\d{4}"
    r"|\d{3}[\s.-]\d{3}[\s.-]\d{4}"
    r")(?!(?:\w|\.\d))"
)


def redact_text(
    text: str,
    candidate_name: str | None = None,
    replacement: str = "Candidate",
) -> str:
    """Strip emails, phone numbers, and candidate name occurrences from text."""
    if not text:
        return text

    result = EMAIL_RE.sub("[email]", text)
    result = PHONE_RE.sub("[phone]", result)

    name = (candidate_name or "").strip()
    if name and name.lower() != "unknown":
        # Replace the full name first (allowing flexible whitespace between tokens).
        tokens = [t for t in name.split() if t]
        if tokens:
            full_pattern = r"\b" + r"\s+".join(re.escape(t) for t in tokens) + r"\b"
            result = re.sub(full_pattern, replacement, result, flags=re.IGNORECASE)

        # Replace individual alphabetic parts of length >= 3 using whole-word boundaries.
        seen: set[str] = set()
        for part in re.findall(r"[A-Za-z]+", name):
            low = part.lower()
            if len(part) < 3 or low in seen:
                continue
            seen.add(low)
            result = re.sub(rf"\b{re.escape(part)}\b", replacement, result, flags=re.IGNORECASE)

    return result


def redact_payload(
    data: Any,
    candidate_name: str | None = None,
    replacement: str = "Candidate",
) -> Any:
    """Recursively redact strings in dicts, lists, and tuples."""
    if isinstance(data, str):
        return redact_text(data, candidate_name=candidate_name, replacement=replacement)
    if isinstance(data, dict):
        return {
            k: redact_payload(v, candidate_name=candidate_name, replacement=replacement)
            for k, v in data.items()
        }
    if isinstance(data, list):
        return [redact_payload(v, candidate_name=candidate_name, replacement=replacement) for v in data]
    if isinstance(data, tuple):
        return tuple(
            redact_payload(v, candidate_name=candidate_name, replacement=replacement) for v in data
        )
    return data
