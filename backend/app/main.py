"""VERITY FastAPI application: wiring of auth, Sentinel, and the 5-agent pipeline."""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents import AgentError
from app.agents.assessment_agent import run_assessment_agent
from app.agents.certificate_agent import finalize_certificate, run_certificate_agent
from app.agents.github_agent import GitHubFetchError, fetch_repo_data, run_github_agent
from app.agents.resume_agent import run_resume_agent
from app.agents.scoring_agent import run_scoring_agent
from app.auth.github_oauth import require_session
from app.auth.github_oauth import router as auth_router
from app.config import BACKEND_DIR, settings
from app.database import db_is_reachable, get_db, init_db
from app.llm_factory import describe_routing
from app.models import AssessmentSession, CandidateRecord, QuarantinedSubmission
from app.security.sentinel import sentinel_runnable

logger = logging.getLogger("verity")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    if not init_db():
        logger.warning("Database unreachable at startup; will retry on first request.")
    yield


app = FastAPI(title="VERITY API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)
app.include_router(auth_router)


# ---------------------------------------------------------------- helpers
def sanitize_filename(name: str | None, fallback: str) -> str:
    base = Path(name or fallback).name
    stem, suffix = Path(base).stem, Path(base).suffix.lower()
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_")[:80] or Path(fallback).stem
    suffix = suffix if re.fullmatch(r"\.[a-z0-9]{1,5}", suffix) else Path(fallback).suffix
    return f"{stem}{suffix}"


def save_upload(data: bytes, filename: str) -> str:
    """Write bytes to the uploads folder under a unique name. Returns a backend-relative path."""
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    target = settings.upload_dir / f"{uuid.uuid4().hex}_{filename}"
    target.write_bytes(data)
    try:
        return target.relative_to(BACKEND_DIR).as_posix()
    except ValueError:
        return target.as_posix()


async def read_limited(upload: UploadFile) -> bytes:
    """Read at most max+1 bytes so oversized files are rejected without loading them fully."""
    return await upload.read(settings.max_upload_bytes + 1)


def agent_http_error(exc: AgentError) -> HTTPException:
    return HTTPException(status_code=503 if exc.unavailable else 502, detail=str(exc))


def serialize_candidate(r: CandidateRecord) -> dict:
    return {
        "id": r.id,
        "session_id": r.session_id,
        "candidate_name": r.candidate_name,
        "resume_filename": r.resume_filename,
        "resume_path": r.resume_path,
        "github_repo": r.github_repo,
        "one_line_description": r.one_line_description,
        "limitations": r.limitations,
        "skill_scores": r.skill_scores,
        "evidence_summary": r.evidence_summary,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


# ---------------------------------------------------------------- routes
@app.get("/health")
def health() -> dict:
    routing = describe_routing()
    return {
        "status": "ok",
        "database": "ok" if db_is_reachable() else "unreachable",
        "github_oauth_configured": settings.github_oauth_configured,
        "session_secret_configured": bool(settings.session_secret),
        "llm_mode": routing["llm_mode"],
        "llm_fallback_on_error": routing["fallback_on_error"],
        "ollama_model": settings.ollama_model,
        "agents": routing["agents"],
    }


@app.post("/api/analyze")
async def analyze(
    request: Request,
    resume: UploadFile = File(...),
    certificate: UploadFile = File(...),
    github_owner: str = Form(...),
    github_repo: str = Form(...),
    db: Session = Depends(get_db),
) -> dict:
    gh_session = require_session(request)
    resume_bytes = await read_limited(resume)
    cert_bytes = await read_limited(certificate)
    resume_name = sanitize_filename(resume.filename, "resume.pdf")
    cert_name = sanitize_filename(certificate.filename, "certificate.pdf")
    repo_full = f"{github_owner}/{github_repo}"

    # Fetch the repo first so Sentinel can scan the README before any LLM sees it.
    try:
        repo_data = await asyncio.to_thread(fetch_repo_data, github_owner, github_repo, gh_session.token)
    except GitHubFetchError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    verdict = await sentinel_runnable.ainvoke(
        {
            "files": [
                {"label": "resume", "filename": resume_name, "file_bytes": resume_bytes, "allowed": ["pdf"]},
                {"label": "certificate", "filename": cert_name, "file_bytes": cert_bytes, "allowed": ["pdf"]},
            ],
            "texts": {"github_readme": repo_data.get("readme", "")},
        }
    )

    if verdict.status == "QUARANTINE":
        db.add(
            QuarantinedSubmission(
                resume_filename=resume_name,
                certificate_filename=cert_name,
                github_repo=repo_full,
                reasons=verdict.reasons,
            )
        )
        db.commit()
        return {"status": "QUARANTINE", "reasons": verdict.reasons}

    resume_path = save_upload(resume_bytes, resume_name)
    save_upload(cert_bytes, cert_name)
    resume_text = verdict.sanitized_texts.get("resume", "")
    cert_text = verdict.sanitized_texts.get("certificate", "")
    repo_data["readme"] = verdict.sanitized_texts.get("github_readme", "")

    try:
        # Agents 1, 2, 3 run in parallel (fan-out).
        resume_data, cert_raw, github_data = await asyncio.gather(
            asyncio.to_thread(run_resume_agent, resume_text),
            asyncio.to_thread(run_certificate_agent, cert_text, cert_bytes),
            asyncio.to_thread(run_github_agent, repo_data),
        )
        # Fan-in: deterministic name match finalizes certificate status.
        cert_data = finalize_certificate(cert_raw, resume_data.get("candidate_name"))
        assessment = await asyncio.to_thread(run_assessment_agent, resume_data, cert_data, github_data)
    except AgentError as exc:
        raise agent_http_error(exc)

    session_row = AssessmentSession(
        id=str(uuid.uuid4()),
        github_repo=repo_full,
        resume_filename=resume_name,
        resume_path=resume_path,
        resume_data=resume_data,
        cert_data=cert_data,
        github_data=github_data,
        public_questions=assessment["public_questions"],
        answer_key=assessment["answer_key"],
    )
    db.add(session_row)
    db.commit()

    return {
        "status": "CLEAN",
        "session_id": session_row.id,
        "public_questions": assessment["public_questions"],
        "preliminary_summary": {
            "candidate_name": resume_data["candidate_name"],
            "claimed_skills": resume_data["claimed_skills"],
            "certificate": {
                "status": cert_data["status"],
                "issuer": cert_data.get("issuer"),
                "course_name": cert_data.get("course_name"),
            },
            "github": {
                "repo": repo_full,
                "project_summary": github_data["project_summary"],
                "verified_skills": github_data["verified_skills"],
                "red_flags": github_data["red_flags"],
            },
        },
    }


class SubmitAssessmentRequest(BaseModel):
    session_id: uuid.UUID
    user_answers: dict[str, Literal["A", "B", "C", "D"]] = Field(default_factory=dict)


@app.post("/api/submit-assessment")
async def submit_assessment(payload: SubmitAssessmentRequest, db: Session = Depends(get_db)) -> dict:
    session_id = str(payload.session_id)
    session_row = db.get(AssessmentSession, session_id)
    if session_row is None:
        raise HTTPException(status_code=404, detail="Assessment session not found.")

    existing = db.query(CandidateRecord).filter(CandidateRecord.session_id == session_id).first()
    if existing:  # one scored record per session, so the assessment can't be retaken for a better score
        return serialize_candidate(existing)

    missing = [qid for qid in session_row.answer_key if qid not in payload.user_answers]
    if missing:
        raise HTTPException(status_code=422, detail=f"Answer all questions before submitting (missing: {', '.join(missing)}).")

    try:
        result = await asyncio.to_thread(
            run_scoring_agent,
            session_row.resume_data,
            session_row.cert_data,
            session_row.github_data,
            session_row.answer_key,
            payload.user_answers,
        )
    except AgentError as exc:
        raise agent_http_error(exc)

    cert, gh, resume = session_row.cert_data, session_row.github_data, session_row.resume_data
    evidence_summary = {
        "resume": {
            "filename": session_row.resume_filename,
            "claimed_skills": resume.get("claimed_skills", []),
            "projects": resume.get("projects", []),
        },
        "certificate": {
            "status": cert.get("status"),
            "issuer": cert.get("issuer"),
            "course_name": cert.get("course_name"),
            "issue_date": cert.get("issue_date"),
            "sig_status": cert.get("sig_status"),
            "url_live": cert.get("url_live"),
            "verification_url": cert.get("verification_url"),
            "name_match": cert.get("name_match"),
            "status_reasons": cert.get("status_reasons", []),
        },
        "github": {
            "repo": session_row.github_repo,
            "html_url": gh.get("html_url"),
            "project_summary": gh.get("project_summary"),
            "verified_skills": gh.get("verified_skills", []),
            "red_flags": gh.get("red_flags", []),
            "languages": gh.get("languages", {}),
            "commit_count": gh.get("commit_count", 0),
        },
        "assessment": result["assessment"],
        "score_breakdown": result["score_breakdown"],
    }

    record = CandidateRecord(
        session_id=session_id,
        candidate_name=result["candidate_name"],
        resume_filename=session_row.resume_filename,
        resume_path=session_row.resume_path,
        github_repo=session_row.github_repo,
        one_line_description=result["one_line_description"],
        limitations=result["limitations"],
        skill_scores=result["skill_scores"],
        evidence_summary=evidence_summary,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return serialize_candidate(record)


@app.get("/api/candidates")
def list_candidates(db: Session = Depends(get_db)) -> list[dict]:
    rows = db.query(CandidateRecord).order_by(CandidateRecord.created_at.desc()).limit(50).all()
    return [serialize_candidate(r) for r in rows]


@app.get("/api/candidates/{candidate_id}")
def get_candidate(candidate_id: int, db: Session = Depends(get_db)) -> dict:
    record = db.get(CandidateRecord, candidate_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Candidate record not found.")
    return serialize_candidate(record)
