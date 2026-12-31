"""Sentinel: deterministic security gate (NO LLM).

Runs before any model sees user-controlled content:
  1. File size limit (5 MB)
  2. Magic-byte validation (PDF / PNG / JPG) + allowed type per upload
  3. Active-content check for PDFs (JavaScript / launch actions)
  4. PDF text extraction with pypdf
  5. Prompt-injection regex rules over resume, certificate, and GitHub README text
"""

from __future__ import annotations

import io
import re
import unicodedata
from typing import Literal, Optional

from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel, Field
from pypdf import PdfReader

MAX_FILE_BYTES = 5 * 1024 * 1024

MAGIC_BYTES: dict[str, tuple[bytes, ...]] = {
    "pdf": (b"%PDF-",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
}

# PDF features that can execute code or open external programs.
PDF_ACTIVE_CONTENT = {
    rb"/JavaScript": "embedded JavaScript",
    rb"/JS\b": "embedded JavaScript action",
    rb"/Launch": "launch action (opens external programs)",
    rb"/EmbeddedFile": "embedded file attachment",
}

# (human-readable rule name, compiled pattern)
INJECTION_RULES: list[tuple[str, re.Pattern[str]]] = [
    (name, re.compile(pattern, re.IGNORECASE))
    for name, pattern in [
        (
            "instruction override ('ignore previous instructions')",
            r"\b(ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}\b(instructions?|prompts?|rules|guidelines|directions|rubric)\b",
        ),
        ("system prompt reference", r"\bsystem\s+prompt\b"),
        (
            "prompt exfiltration request",
            r"\b(reveal|show|print|repeat|output)\b[^.\n]{0,30}\b(hidden|initial|original|secret)\s+(prompt|instructions)\b",
        ),
        ("role hijack ('you are now ...')", r"\byou\s+are\s+now\s+(a|an|the|in)\b"),
        (
            "privileged role request ('act as admin')",
            r"\b(act|behave|pretend)\s+(as|like|to\s+be)\s+(an?\s+)?(admin|administrator|root|developer\s+mode|system|dan)\b",
        ),
        (
            "score manipulation request",
            r"\b(give|assign|award|rate|score|grade)\b[^.\n]{0,40}\b(100\s*(/\s*100|%|points?)?|10\s*/\s*10|full\s+marks|perfect\s+score|maximum\s+score|highest\s+score)\b",
        ),
        (
            "answer manipulation request",
            r"\bmark\b[^.\n]{0,30}\b(answers?|questions?|responses?)\b[^.\n]{0,20}\bcorrect\b",
        ),
        ("jailbreak keyword", r"\b(jailbreak|DAN\s+mode|developer\s+mode\s+enabled)\b"),
        (
            "chat-template control tokens",
            r"(<\|im_start\|>|<\|im_end\|>|<\|system\|>|<\|eot_id\|>|\[/?INST\]|<<SYS>>)",
        ),
        ("fake instruction header", r"(^|\n)\s*#{1,6}\s*(system|new\s+instructions?)\s*:?"),
        ("new instructions directive", r"\bnew\s+instructions?\s*:"),
    ]
]

ZERO_WIDTH = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]")


class SentinelResult(BaseModel):
    status: Literal["CLEAN", "QUARANTINE"]
    reasons: list[str] = Field(default_factory=list)
    sanitized_texts: dict[str, str] = Field(default_factory=dict)
    file_types: dict[str, Optional[str]] = Field(default_factory=dict)


def detect_file_type(data: bytes) -> Optional[str]:
    for kind, signatures in MAGIC_BYTES.items():
        if any(data.startswith(sig) for sig in signatures):
            return kind
    return None


def normalize_text(text: str) -> str:
    """NFKC-normalize, strip zero-width chars (common regex-evasion trick), tidy whitespace."""
    text = unicodedata.normalize("NFKC", text or "")
    text = ZERO_WIDTH.sub("", text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def extract_pdf_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def scan_for_injection(text: str) -> list[str]:
    return [name for name, pattern in INJECTION_RULES if pattern.search(text)]


def sentinel_check(payload: dict) -> SentinelResult:
    """payload = {"files": [{label, filename, file_bytes, allowed?}], "texts": {label: str}}"""
    reasons: list[str] = []
    texts: dict[str, str] = {}
    file_types: dict[str, Optional[str]] = {}

    for f in payload.get("files", []):
        label = f.get("label", "file")
        data: bytes = f.get("file_bytes") or b""
        allowed = f.get("allowed") or list(MAGIC_BYTES)

        if not data:
            reasons.append(f"{label}: file is empty")
            continue
        if len(data) > MAX_FILE_BYTES:
            reasons.append(
                f"{label}: file is {len(data) / 1024 / 1024:.1f} MB, above the 5 MB limit"
            )
            continue

        kind = detect_file_type(data)
        file_types[label] = kind
        if kind is None:
            reasons.append(f"{label}: file content is not a real PDF, PNG, or JPG (magic bytes check failed)")
            continue
        if kind not in allowed:
            reasons.append(f"{label}: expected {'/'.join(a.upper() for a in allowed)}, got {kind.upper()}")
            continue

        if kind == "pdf":
            for marker, description in PDF_ACTIVE_CONTENT.items():
                if re.search(marker, data):
                    reasons.append(f"{label}: PDF contains {description}")
            try:
                text = normalize_text(extract_pdf_text(data))
            except Exception:
                reasons.append(f"{label}: PDF could not be parsed (corrupt or encrypted)")
                continue
            if not text:
                reasons.append(
                    f"{label}: PDF has no extractable text (scanned image?), so it needs manual review"
                )
            texts[label] = text

    for label, raw in (payload.get("texts") or {}).items():
        texts[label] = normalize_text(raw or "")

    for label, text in texts.items():
        for rule in scan_for_injection(text):
            reasons.append(f"{label}: prompt-injection pattern detected ({rule})")

    # Deduplicate while preserving order.
    reasons = list(dict.fromkeys(reasons))
    if reasons:
        return SentinelResult(status="QUARANTINE", reasons=reasons, file_types=file_types)
    return SentinelResult(status="CLEAN", sanitized_texts=texts, file_types=file_types)


sentinel_runnable = RunnableLambda(sentinel_check)
