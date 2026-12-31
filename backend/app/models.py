"""Database schema (PostgreSQL via SQLAlchemy). OAuth tokens are never stored here."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class QuarantinedSubmission(Base):
    __tablename__ = "quarantined_submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    resume_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    certificate_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    github_repo: Mapped[str] = mapped_column(String(255), nullable=False)
    reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class AssessmentSession(Base):
    __tablename__ = "assessment_sessions"

    id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    github_repo: Mapped[str] = mapped_column(String(255), nullable=False)
    resume_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    resume_path: Mapped[str] = mapped_column(String(512), nullable=False)
    resume_data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    cert_data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    github_data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    public_questions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    answer_key: Mapped[dict[str, dict[str, str]]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class CandidateRecord(Base):
    __tablename__ = "candidate_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("assessment_sessions.id"),
        nullable=False,
        unique=True,
        index=True,
    )
    candidate_name: Mapped[str] = mapped_column(String(255), nullable=False)
    resume_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    resume_path: Mapped[str] = mapped_column(String(512), nullable=False)
    github_repo: Mapped[str] = mapped_column(String(255), nullable=False)
    one_line_description: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[str] = mapped_column(Text, nullable=False)
    skill_scores: Mapped[dict[str, int]] = mapped_column(JSON, nullable=False)
    evidence_summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
