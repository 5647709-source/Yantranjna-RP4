from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class QuarantinedSubmission(Base):
    __tablename__ = "quarantined_submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    resume_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    certificate_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    github_owner: Mapped[str] = mapped_column(String(255), nullable=False)
    github_repo: Mapped[str] = mapped_column(String(255), nullable=False)
    reasons: Mapped[List[str]] = mapped_column(JSON, nullable=False)
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING_REVIEW")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class AssessmentSession(Base):
    __tablename__ = "assessment_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    resume_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    certificate_reference: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    github_owner: Mapped[str] = mapped_column(String(255), nullable=False)
    github_repo: Mapped[str] = mapped_column(String(255), nullable=False)
    resume_analysis: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    certificate_analysis: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    github_analysis: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    public_questions: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False)
    answer_key: Mapped[Dict[str, Dict[str, str]]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class CandidateRecord(Base):
    __tablename__ = "candidate_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("assessment_sessions.id"), nullable=False, index=True
    )
    candidate_name: Mapped[str] = mapped_column(String(255), nullable=False)
    resume_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    skill_scores: Mapped[Dict[str, int]] = mapped_column(JSON, nullable=False)
    one_line_description: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
