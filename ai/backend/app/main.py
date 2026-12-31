import asyncio
import hashlib
import os
import uuid
from contextlib import asynccontextmanager
from typing import Dict, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.assessment_agent import run_assessment_agent
from app.agents.certificate_agent import (
    finalize_certificate_verification,
    run_certificate_agent,
)
from app.agents.github_agent import fetch_repo_data, run_github_agent
from app.agents.resume_agent import run_resume_agent
from app.agents.scoring_agent import run_scoring_agent
from app.database import get_db, init_db
from app.models import AssessmentSession, CandidateRecord, QuarantinedSubmission
from app.security.sentinel import sentinel_runnable


class SubmitAssessmentRequest(BaseModel):
    session_id: str
    user_answers: Dict[str, str] = Field(default_factory=dict)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


def _parse_cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


app = FastAPI(title="VERITY MVP Backend", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _file_reference(filename: Optional[str], content: bytes, fallback: str) -> str:
    safe_name = os.path.basename(filename or fallback)
    digest = hashlib.sha256(content).hexdigest()[:12]
    return f"{safe_name}#{digest}"


def _serialize_candidate(record: CandidateRecord) -> dict:
    return {
        "id": record.id,
        "session_id": record.session_id,
        "candidate_name": record.candidate_name,
        "resume_reference": record.resume_reference,
        "skill_scores": record.skill_scores,
        "one_line_description": record.one_line_description,
        "limitations": record.limitations,
        "created_at": record.created_at.isoformat() if record.created_at else None,
    }


@app.get("/health")
def health_check() -> dict:
    return {"status": "ok"}


@app.post("/api/analyze")
async def analyze_submission(
    resume: UploadFile = File(...),
    certificate: UploadFile = File(...),
    github_owner: str = Form(...),
    github_repo: str = Form(...),
    github_token: Optional[str] = Form(None),
    db: Session = Depends(get_db),
) -> dict:
    resume_bytes = await resume.read()
    cert_bytes = await certificate.read()

    # Fetch GitHub repository data first so Sentinel can scan the README before any LLM call.
    repo_data = await asyncio.to_thread(
        fetch_repo_data, github_owner, github_repo, github_token
    )

    sentinel_res = sentinel_runnable.invoke(
        {
            "files": [
                {
                    "label": "resume",
                    "filename": resume.filename or "resume.pdf",
                    "file_bytes": resume_bytes,
                },
                {
                    "label": "certificate",
                    "filename": certificate.filename or "certificate.pdf",
                    "file_bytes": cert_bytes,
                },
            ],
            "texts": {
                "github_readme": repo_data.get("readme_full", repo_data.get("readme", ""))
            },
        }
    )

    if sentinel_res.status == "QUARANTINE":
        quarantined = QuarantinedSubmission(
            resume_filename=os.path.basename(resume.filename or "resume.pdf"),
            certificate_filename=os.path.basename(certificate.filename or "certificate.pdf"),
            github_owner=github_owner,
            github_repo=github_repo,
            reasons=sentinel_res.reasons,
            metadata_json={
                "resume_size_bytes": len(resume_bytes),
                "certificate_size_bytes": len(cert_bytes),
                "github_fetch_errors": repo_data.get("fetch_errors", []),
            },
            status="PENDING_REVIEW",
        )
        db.add(quarantined)
        db.commit()
        db.refresh(quarantined)
        return {
            "status": "QUARANTINE",
            "quarantine_id": quarantined.id,
            "reasons": sentinel_res.reasons,
        }

    resume_text = sentinel_res.sanitized_texts.get("resume", "")
    cert_text = sentinel_res.sanitized_texts.get("certificate", "")

    # Run Agents 1, 2, and 3 concurrently; Agent 3 analyzes the repo independently.
    resume_result, cert_raw, github_result = await asyncio.gather(
        asyncio.to_thread(run_resume_agent, resume_text),
        asyncio.to_thread(run_certificate_agent, cert_text, cert_bytes),
        asyncio.to_thread(run_github_agent, repo_data),
    )

    resume_dict = (
        resume_result.model_dump()
        if hasattr(resume_result, "model_dump")
        else dict(resume_result)
    )
    github_dict = (
        github_result.model_dump()
        if hasattr(github_result, "model_dump")
        else dict(github_result)
    )
    cert_dict = finalize_certificate_verification(
        cert_raw, resume_dict.get("candidate_name", "")
    )

    assessment = await asyncio.to_thread(
        run_assessment_agent, resume_dict, cert_dict, github_dict
    )

    session_id = str(uuid.uuid4())
    session_row = AssessmentSession(
        id=session_id,
        resume_reference=_file_reference(resume.filename, resume_bytes, "resume.pdf"),
        certificate_reference=_file_reference(
            certificate.filename, cert_bytes, "certificate.pdf"
        ),
        github_owner=github_owner,
        github_repo=github_repo,
        resume_analysis=resume_dict,
        certificate_analysis=cert_dict,
        github_analysis=github_dict,
        public_questions=assessment["public_questions"],
        answer_key=assessment["answer_key"],
    )
    db.add(session_row)
    db.commit()

    return {
        "status": "CLEAN",
        "session_id": session_id,
        "public_questions": assessment["public_questions"],
    }


@app.post("/api/submit-assessment")
async def submit_assessment(
    payload: SubmitAssessmentRequest,
    db: Session = Depends(get_db),
) -> dict:
    session_row = (
        db.query(AssessmentSession)
        .filter(AssessmentSession.id == payload.session_id)
        .first()
    )
    if not session_row:
        raise HTTPException(status_code=404, detail="Assessment session not found")

    scoring_result = await asyncio.to_thread(
        run_scoring_agent,
        session_row.resume_analysis,
        session_row.certificate_analysis,
        session_row.github_analysis,
        session_row.answer_key,
        payload.user_answers,
    )

    record = CandidateRecord(
        session_id=session_row.id,
        candidate_name=scoring_result["candidate_name"],
        resume_reference=session_row.resume_reference,
        skill_scores=scoring_result["skill_scores"],
        one_line_description=scoring_result["one_line_description"],
        limitations=scoring_result["limitations"],
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return _serialize_candidate(record)


@app.get("/api/candidates/{candidate_id}")
def get_candidate(candidate_id: int, db: Session = Depends(get_db)) -> dict:
    record = db.query(CandidateRecord).filter(CandidateRecord.id == candidate_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Candidate not found")
    return _serialize_candidate(record)
