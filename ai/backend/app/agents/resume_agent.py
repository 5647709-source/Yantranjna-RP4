import os
from typing import List

from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field


class ProjectClaim(BaseModel):
    name: str
    technologies: List[str] = Field(default_factory=list)
    summary: str


class ResumeAnalysis(BaseModel):
    candidate_name: str = Field(description="Candidate's full name, or 'Unknown'")
    claimed_skills: List[str] = Field(
        default_factory=list, description="List of technical skills claimed"
    )
    projects: List[ProjectClaim] = Field(default_factory=list)


_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Extract only the candidate's name, claimed technical skills, and projects "
            "from the resume. Do not invent or assume anything.",
        ),
        ("user", "{resume_text}"),
    ]
)


def _get_llm() -> ChatOllama:
    return ChatOllama(
        model=os.getenv("OLLAMA_MODEL", "llama3.2:1b"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        temperature=0,
    )


def run_resume_agent(resume_text: str) -> ResumeAnalysis:
    """Extract structured candidate info and claimed skills from sanitized resume text."""
    if not resume_text or not resume_text.strip():
        return ResumeAnalysis(candidate_name="Unknown", claimed_skills=[], projects=[])

    chain = _prompt | _get_llm().with_structured_output(ResumeAnalysis)
    return chain.invoke({"resume_text": resume_text})
