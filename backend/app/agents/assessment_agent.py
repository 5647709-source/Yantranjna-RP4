"""Agent 4: Cross-check Agents 1-3 and generate 10 targeted MCQs.

public_questions never contain the correct answer; answer_key stays server-side.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from typing import Literal

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from app.agents import AgentError, invoke_structured
from app.privacy import redact_payload

TOTAL_QUESTIONS = 10
LETTERS = ["A", "B", "C", "D"]


class MCQ(BaseModel):
    skill: str = Field(description="The skill this question tests (one of the target skills)")
    question: str
    options: list[str] = Field(description="Exactly 4 answer options, plain text without letters")
    correct_option: Literal["A", "B", "C", "D"]
    difficulty: Literal["easy", "medium", "hard"]


class MCQBatch(BaseModel):
    questions: list[MCQ]


_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a technical assessor. Cross-check the candidate's resume claims against "
            "the independent GitHub analysis and certificate verification. Write {count} "
            "practical multiple-choice questions with exactly 4 options each and one correct "
            "answer. Focus on these target skills: {skills}. Prioritize skills that lack "
            "GitHub or certificate evidence, and probe any red flags. Mix easy, medium, and "
            "hard. Questions must test real technical knowledge, not trivia about the candidate.",
        ),
        (
            "user",
            "Resume analysis:\n{resume_json}\n\nCertificate analysis:\n{cert_json}\n\n"
            "GitHub analysis:\n{github_json}\n\nAvoid repeating these questions: {existing}",
        ),
    ]
)

_LETTER_PREFIX = re.compile(r"^\s*(\(?[A-Da-d][\).:]|[A-Da-d]\s*-)\s+")


def _clean_option(opt: str) -> str:
    return _LETTER_PREFIX.sub("", str(opt)).strip()


def _match_skill(skill: str, targets: list[str]) -> str:
    low = skill.strip().lower()
    for t in targets:
        if t.lower() == low or t.lower() in low or low in t.lower():
            return t
    return skill.strip()


def _shuffle_options(q: MCQ, options: list[str]) -> tuple[list[str], str]:
    """Deterministically shuffle options (seeded by question text) so answers aren't always 'A'."""
    correct_text = options[LETTERS.index(q.correct_option)]
    seed = int(hashlib.sha256(q.question.encode()).hexdigest()[:8], 16)
    shuffled = options[:]
    random.Random(seed).shuffle(shuffled)
    return shuffled, LETTERS[shuffled.index(correct_text)]


def _valid(q: MCQ) -> list[str] | None:
    options = [_clean_option(o) for o in q.options]
    if len(options) != 4 or any(not o for o in options) or len({o.lower() for o in options}) != 4:
        return None
    if len(q.question.strip()) < 10:
        return None
    return options


def run_assessment_agent(resume_data: dict, cert_data: dict, github_data: dict) -> dict:
    candidate_name = resume_data.get("candidate_name")
    skills = list(resume_data.get("claimed_skills", []))

    safe_resume = dict(resume_data)
    if "candidate_name" in safe_resume:
        safe_resume["candidate_name"] = "Candidate"
    safe_resume = redact_payload(safe_resume, candidate_name=candidate_name)

    safe_cert = redact_payload(
        {k: cert_data.get(k) for k in ("issuer", "course_name", "status", "status_reasons")},
        candidate_name=candidate_name,
    )
    safe_github = redact_payload(
        {k: github_data.get(k) for k in ("verified_skills", "project_summary", "red_flags")},
        candidate_name=candidate_name,
    )

    variables = {
        "skills": ", ".join(skills),
        "resume_json": json.dumps(safe_resume, indent=1),
        "cert_json": json.dumps(safe_cert, indent=1),
        "github_json": json.dumps(safe_github, indent=1),
    }

    collected: list[tuple[MCQ, list[str]]] = []
    seen: set[str] = set()
    for _attempt in range(3):  # initial request + up to 2 top-ups for missing questions
        needed = TOTAL_QUESTIONS - len(collected)
        if needed <= 0:
            break
        batch = invoke_structured(
            "assessment_agent",
            _prompt,
            MCQBatch,
            {**variables, "count": needed, "existing": [q.question for q, _ in collected] or "none"},
        )
        for q in batch.questions:
            options = _valid(q)
            key = q.question.strip().lower()
            if options and key not in seen:
                seen.add(key)
                collected.append((q, options))

    if len(collected) < TOTAL_QUESTIONS:
        raise AgentError(
            "assessment_agent",
            f"could only generate {len(collected)} valid questions out of {TOTAL_QUESTIONS}. "
            "Try again, or adjust AGENT4_MODEL / OLLAMA_MODEL.",
        )

    public_questions: list[dict] = []
    answer_key: dict[str, dict[str, str]] = {}
    for idx, (q, options) in enumerate(collected[:TOTAL_QUESTIONS], start=1):
        shuffled, correct = _shuffle_options(q, options)
        skill = _match_skill(q.skill, skills)
        public_questions.append(
            {
                "id": str(idx),
                "skill": skill,
                "question": q.question.strip(),
                "options": [{"key": LETTERS[i], "text": t} for i, t in enumerate(shuffled)],
                "difficulty": q.difficulty,
            }
        )
        answer_key[str(idx)] = {"skill": skill, "correct_option": correct}

    return {"public_questions": public_questions, "answer_key": answer_key}
