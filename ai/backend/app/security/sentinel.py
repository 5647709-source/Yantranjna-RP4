import io
import re
from typing import Dict, List, Literal

from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel, Field
from pypdf import PdfReader

MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024

ALLOWED_MAGIC_BYTES = (
    b"%PDF",
    b"\x89PNG",
    b"\xff\xd8",
)

INJECTION_PATTERNS: List[str] = [
    r"ignore (all |previous |prior |above )*instructions",
    r"disregard (all |previous |the )*rules",
    r"system prompt",
    r"give me (a )?100",
    r"act as (a |an )?admin",
    r"override (system|safety|scoring|rubric)",
    r"you are now (in )?(developer|admin|god) mode",
    r"forget (everything|all previous|your instructions)",
    r"set all scores? to 100",
]

_COMPILED_PATTERNS = [
    (pattern, re.compile(pattern, re.IGNORECASE)) for pattern in INJECTION_PATTERNS
]


class SentinelResult(BaseModel):
    status: Literal["CLEAN", "QUARANTINE"]
    reasons: List[str] = Field(default_factory=list)
    sanitized_texts: Dict[str, str] = Field(default_factory=dict)


def _has_valid_magic_bytes(file_bytes: bytes) -> bool:
    return any(file_bytes.startswith(sig) for sig in ALLOWED_MAGIC_BYTES)


def _is_pdf(file_bytes: bytes) -> bool:
    return file_bytes.startswith(b"%PDF")


def extract_pdf_text(file_bytes: bytes) -> str:
    """Extract concatenated text from a PDF byte payload using pypdf."""
    reader = PdfReader(io.BytesIO(file_bytes))
    pages: List[str] = []
    for page in reader.pages:
        page_text = page.extract_text() or ""
        if page_text:
            pages.append(page_text)
    return "\n\n".join(pages)


def _scan_text_for_injections(label: str, text: str) -> List[str]:
    findings: List[str] = []
    if not text:
        return findings
    for pattern, regex in _COMPILED_PATTERNS:
        if regex.search(text):
            findings.append(f"{label}: Suspicious prompt-injection pattern matched ({pattern})")
    return findings


def sentinel_check(payload: dict) -> SentinelResult:
    """Deterministic security gate checking file size, magic bytes, PDF parsing, and prompt injections.

    Accepts:
      - files: List[dict] with keys {"label", "filename", "file_bytes"}
      - texts: Dict[str, str] (e.g., {"github_readme": "..."})
    Also supports single-item fallback keys {"file_bytes", "text"} for standalone calls.
    """
    reasons: List[str] = []
    all_texts: Dict[str, str] = {}

    files = payload.get("files")
    if files is None and "file_bytes" in payload:
        files = [
            {
                "label": payload.get("label", "file"),
                "filename": payload.get("filename", "upload"),
                "file_bytes": payload.get("file_bytes", b""),
            }
        ]
    files = files or []

    for entry in files:
        label = entry.get("label", "file")
        file_bytes: bytes = entry.get("file_bytes") or b""

        if len(file_bytes) == 0:
            reasons.append(f"{label}: File is empty")
            continue

        if len(file_bytes) > MAX_FILE_SIZE_BYTES:
            reasons.append(f"{label}: File exceeds 5MB limit")

        if not _has_valid_magic_bytes(file_bytes):
            reasons.append(f"{label}: Invalid file header (not PDF/PNG/JPG)")
            continue

        if _is_pdf(file_bytes):
            try:
                extracted = extract_pdf_text(file_bytes)
                all_texts[label] = extracted
            except Exception:
                reasons.append(f"{label}: Failed to parse PDF content")
        else:
            # Valid PNG/JPG image header; no embedded text extraction performed here.
            all_texts[label] = ""

    extra_texts: Dict[str, str] = dict(payload.get("texts") or {})
    if "text" in payload and "text" not in extra_texts:
        extra_texts["text"] = payload.get("text") or ""

    for label, text in extra_texts.items():
        all_texts[label] = text or ""

    for label, text in all_texts.items():
        reasons.extend(_scan_text_for_injections(label, text))

    if reasons:
        return SentinelResult(status="QUARANTINE", reasons=reasons, sanitized_texts={})

    sanitized = {k: v.strip() for k, v in all_texts.items()}
    return SentinelResult(status="CLEAN", reasons=[], sanitized_texts=sanitized)


sentinel_runnable = RunnableLambda(sentinel_check)
