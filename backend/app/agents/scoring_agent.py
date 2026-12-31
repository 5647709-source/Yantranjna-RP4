"""Agent 5: Deterministic skill scoring + LLM-written narrative.

Rubric per skill (pure Python, the LLM never touches numbers):
  - Assessment: up to 50 pts  = round_half_up(correct / questions_for_skill * 50)
  - GitHub:     35 pts if the skill is in Agent 3's verified_skills, minus 10 if any red flags
  - Certificate: 15 pts if certificate status is VERIFIED and the course covers the skill
  - Total capped at 100.
"""

from __future__ import annotations

import json
import re

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from app.agents import invoke_structured
from app.privacy import redact_payload, redact_text

MCQ_MAX = 50
GITHUB_MAX = 35
GITHUB_RED_FLAG_PENALTY = 10
CERT_MAX = 15


class CandidateNarrative(BaseModel):
    one_line_description: str = Field(description="One factual sentence about demonstrated skills")
    limitations: str = Field(description="One or two sentences on what this evidence does NOT prove")


_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Write a factual one-line description of the candidate's demonstrated skills and a "
            "short limitations note on what this evidence does not prove. Base it strictly on "
            "the provided scores and evidence. Do not mention numbers you were not given and "
            "do not invent achievements.",
        ),
        (
            "user",
            "Skill scores (0-100): {scores}\nGitHub project: {project_summary}\n"
            "GitHub red flags: {red_flags}\nCertificate: {cert_status} ({course})\n"
            "Assessment: {correct}/{total} correct",
        ),
    ]
)


def _tokens(s: str) -> list[str]:
    return re.findall(r"[a-z0-9+#]+", (s or "").lower())


def skill_matches(skill: str, evidence: str) -> bool:
    """All tokens of `skill` appear in `evidence` (e.g. 'AWS' matches 'AWS Lambda')."""
    st, et = _tokens(skill), set(_tokens(evidence))
    return bool(st) and all(t in et for t in st)


def _round_half_up(numerator: int, denominator: int) -> int:
    return (2 * numerator + denominator) // (2 * denominator)


def score_skills(
    skills: list[str],
    github_data: dict,
    cert_data: dict,
    answer_key: dict,
    user_answers: dict,
) -> tuple[dict[str, int], dict[str, dict]]:
    verified = github_data.get("verified_skills", []) or []
    has_red_flags = bool(github_data.get("red_flags"))
    cert_ok = cert_data.get("status") == "VERIFIED"
    course = cert_data.get("course_name") or ""

    scores: dict[str, int] = {}
    breakdown: dict[str, dict] = {}
    for skill in skills:
        qids = [qid for qid, meta in answer_key.items() if meta["skill"].lower() == skill.lower()]
        correct = sum(
            1 for qid in qids if str(user_answers.get(str(qid), "")).upper() == answer_key[qid]["correct_option"]
        )
        mcq = _round_half_up(correct * MCQ_MAX, len(qids)) if qids else 0

        on_github = any(skill_matches(skill, v) for v in verified)
        github = max(0, GITHUB_MAX - (GITHUB_RED_FLAG_PENALTY if has_red_flags else 0)) if on_github else 0

        cert = CERT_MAX if (cert_ok and skill_matches(skill, course)) else 0

        scores[skill] = min(100, mcq + github + cert)
        breakdown[skill] = {
            "assessment_points": mcq,
            "github_points": github,
            "certificate_points": cert,
            "questions": len(qids),
            "correct": correct,
        }
    return scores, breakdown


def scored_skills(resume_data: dict, answer_key: dict) -> list[str]:
    """Claimed skills plus any other skill the assessment actually tested."""
    skills = list(resume_data.get("claimed_skills", []))
    lower = {s.lower() for s in skills}
    for meta in answer_key.values():
        if meta["skill"].lower() not in lower:
            skills.append(meta["skill"])
            lower.add(meta["skill"].lower())
    return skills


def run_scoring_agent(
    resume_data: dict, cert_data: dict, github_data: dict, answer_key: dict, user_answers: dict
) -> dict:
    skills = scored_skills(resume_data, answer_key)
    scores, breakdown = score_skills(skills, github_data, cert_data, answer_key, user_answers)
    total_correct = sum(
        1 for qid, meta in answer_key.items() if str(user_answers.get(qid, "")).upper() == meta["correct_option"]
    )

    candidate_name = resume_data.get("candidate_name")
    narrative = invoke_structured(
        "scoring_agent",
        _prompt,
        CandidateNarrative,
        {
            "scores": json.dumps(scores),
            "project_summary": redact_text(
                github_data.get("project_summary", ""), candidate_name=candidate_name
            ),
            "red_flags": redact_payload(
                github_data.get("red_flags", []) or "none", candidate_name=candidate_name
            ),
            "cert_status": cert_data.get("status"),
            "course": redact_text(
                cert_data.get("course_name") or "unknown course", candidate_name=candidate_name
            ),
            "correct": total_correct,
            "total": len(answer_key),
        },
    )

    return {
        "candidate_name": resume_data.get("candidate_name") or "Unknown",
        "skill_scores": scores,
        "score_breakdown": breakdown,
        "assessment": {"correct": total_correct, "total": len(answer_key)},
        "one_line_description": narrative.one_line_description.strip(),
        "limitations": narrative.limitations.strip(),
    }
