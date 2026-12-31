import json
import os
from typing import Any, Dict, List

from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field


class CandidateSummary(BaseModel):
    one_line_description: str = Field(
        description="One-line factual summary of demonstrated skills"
    )
    limitations: str = Field(
        description="One-line note on what this evidence does not prove"
    )


_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Write a factual one-line description and one-line limitation based strictly "
            "on the computed skill scores and GitHub red flags. Do not invent or change scores.",
        ),
        (
            "user",
            "Skill scores: {scores_json}\nGitHub red flags: {red_flags}",
        ),
    ]
)


def _get_llm() -> ChatOllama:
    return ChatOllama(
        model=os.getenv("OLLAMA_MODEL", "llama3.2:1b"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        temperature=0,
    )


def calculate_skill_scores(
    claimed_skills: List[str],
    github_data: dict,
    cert_data: dict,
    answer_key: Dict[Any, Dict[str, str]],
    user_answers: Dict[Any, str],
) -> Dict[str, int]:
    """Strictly deterministic scoring rubric:
    - Assessment MCQs: 50 pts (proportional to correct answers for that skill)
    - GitHub evidence: 35 pts (-10 penalty if repo has red flags)
    - Verified certificate: 15 pts (only if status == 'VERIFIED' and skill matches course)
    """
    gh_skills = {str(s).strip().lower() for s in github_data.get("verified_skills", [])}
    has_red_flags = bool(github_data.get("red_flags"))
    cert_course = (cert_data.get("course_name") or "").lower()
    cert_ok = cert_data.get("status") == "VERIFIED"

    normalized_answers = {
        str(k): str(v).strip().upper() for k, v in (user_answers or {}).items()
    }

    scores: Dict[str, int] = {}
    for skill in claimed_skills:
        s_low = skill.strip().lower()
        if not s_low:
            continue

        # Assessment (50 pts)
        q_ids = [
            str(qid)
            for qid, meta in answer_key.items()
            if (meta.get("skill") or "").strip().lower() == s_low
        ]
        if q_ids:
            correct = sum(
                1
                for qid in q_ids
                if normalized_answers.get(qid)
                == (answer_key.get(qid, answer_key.get(int(qid) if qid.isdigit() else qid, {})).get("correct_option") or "").strip().upper()
            )
            mcq_pts = round((correct / len(q_ids)) * 50)
        else:
            mcq_pts = 0

        # GitHub (35 pts, -10 penalty if red flags exist)
        gh_pts = 35 if s_low in gh_skills else 0
        if gh_pts and has_red_flags:
            gh_pts -= 10

        # Certificate (15 pts)
        cert_pts = 15 if (cert_ok and s_low in cert_course) else 0

        scores[skill] = min(100, max(0, mcq_pts + gh_pts + cert_pts))

    return scores


def run_scoring_agent(
    resume_data: dict,
    cert_data: dict,
    github_data: dict,
    answer_key: Dict[Any, Dict[str, str]],
    user_answers: Dict[Any, str],
) -> dict:
    """Compute scores deterministically in Python, then generate factual summary text via LLM."""
    skill_scores = calculate_skill_scores(
        claimed_skills=resume_data.get("claimed_skills", []),
        github_data=github_data,
        cert_data=cert_data,
        answer_key=answer_key,
        user_answers=user_answers,
    )

    chain = _prompt | _get_llm().with_structured_output(CandidateSummary)
    summary: CandidateSummary = chain.invoke(
        {
            "scores_json": json.dumps(skill_scores),
            "red_flags": github_data.get("red_flags", []),
        }
    )

    return {
        "candidate_name": resume_data.get("candidate_name", "Unknown"),
        "skill_scores": skill_scores,
        "one_line_description": summary.one_line_description,
        "limitations": summary.limitations,
    }
