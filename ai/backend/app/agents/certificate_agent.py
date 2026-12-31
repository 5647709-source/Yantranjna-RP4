import io
import os
import re
from typing import Optional

import requests
from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama
from pydantic import BaseModel
from pyhanko.pdf_utils.reader import PdfFileReader
from pyhanko.sign.validation import validate_pdf_signature


class CertInfo(BaseModel):
    candidate_name: Optional[str] = None
    issuer: Optional[str] = None
    course_name: Optional[str] = None
    date: Optional[str] = None
    verification_url: Optional[str] = None


_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Extract certificate details strictly from the text. Return null for missing fields.",
        ),
        ("user", "{cert_text}"),
    ]
)


def _get_llm() -> ChatOllama:
    return ChatOllama(
        model=os.getenv("OLLAMA_MODEL", "llama3.2:1b"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        temperature=0,
    )


def check_pdf_signature(pdf_bytes: bytes) -> str:
    """Deterministically verify an embedded PDF digital signature using pyHanko."""
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        return "NOT_A_PDF"
    try:
        reader = PdfFileReader(io.BytesIO(pdf_bytes))
        sigs = reader.embedded_signatures
        if not sigs:
            return "NO_EMBEDDED_SIGNATURE"
        status = validate_pdf_signature(sigs[0])
        return "VALID_SIGNATURE" if (status.intact and status.valid) else "INVALID_SIGNATURE"
    except Exception:
        return "SIGNATURE_CHECK_ERROR"


def check_verification_url(url: Optional[str]) -> bool:
    """Deterministically verify that a certificate verification URL responds with HTTP 200."""
    if not url or not url.startswith(("http://", "https://")):
        return False
    try:
        response = requests.get(url, timeout=5, allow_redirects=True)
        return response.status_code == 200
    except requests.RequestException:
        return False


def _normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def check_name_match(resume_name: Optional[str], cert_candidate_name: Optional[str]) -> bool:
    """Deterministically check whether the resume candidate name matches the certificate name."""
    if not resume_name or not cert_candidate_name:
        return False
    r_norm = _normalize_name(resume_name)
    c_norm = _normalize_name(cert_candidate_name)
    if not r_norm or not c_norm or r_norm == "unknown" or c_norm == "unknown":
        return False
    if r_norm in c_norm or c_norm in r_norm:
        return True
    r_tokens = set(r_norm.split())
    c_tokens = set(c_norm.split())
    return bool(r_tokens and c_tokens and (r_tokens.issubset(c_tokens) or c_tokens.issubset(r_tokens)))


def finalize_certificate_verification(cert_result: dict, resume_name: str) -> dict:
    """Attach deterministic name_match and final VERIFIED/UNVERIFIED status after fan-in."""
    result = dict(cert_result)
    name_match = check_name_match(resume_name, result.get("candidate_name"))
    sig_valid = result.get("sig_status") == "VALID_SIGNATURE"
    url_live = bool(result.get("url_live"))
    status = "VERIFIED" if (sig_valid or url_live) and name_match else "UNVERIFIED"
    result["name_match"] = name_match
    result["status"] = status
    return result


def run_certificate_agent(
    cert_text: str,
    cert_bytes: bytes,
    resume_name: Optional[str] = None,
) -> dict:
    """Extract certificate metadata and run deterministic pyHanko & URL verification checks.

    If resume_name is omitted (parallel fan-out before Agent 1 finishes), returns
    status='PENDING_NAME_MATCH' so finalize_certificate_verification can complete it.
    """
    if cert_text and cert_text.strip():
        chain = _prompt | _get_llm().with_structured_output(CertInfo)
        info = chain.invoke({"cert_text": cert_text})
    else:
        info = CertInfo()

    sig_status = check_pdf_signature(cert_bytes)
    url_live = check_verification_url(info.verification_url)

    result = {
        **info.model_dump(),
        "sig_status": sig_status,
        "url_live": url_live,
        "name_match": False,
        "status": "PENDING_NAME_MATCH",
    }

    if resume_name is not None:
        return finalize_certificate_verification(result, resume_name)
    return result
