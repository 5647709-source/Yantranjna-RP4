import json
import os
from typing import Dict, List, Literal

from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field


class AssessmentQuestion(BaseModel):
    id: int
    skill: str
    question: str
    options: List[str] = Field(
        min_length=4, max_length=4, description="4 choices starting with A), B), C), D)"
    )
    correct_option: Literal["A", "B", "C", "D"]
    difficulty: Literal["easy", "medium", "hard"]


class Assessment(BaseModel):
    questions: List[AssessmentQuestion] = Field(description="Exactly 10 targeted MCQs")


_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a technical assessor. Cross-check the candidate's resume claims against "
            "the independent GitHub repository analysis and certificate verification result. "
            "Generate exactly 10 practical MCQs covering claimed skills, certificates, and "
            "GitHub projects. Prioritize claimed skills that lack GitHub or certificate proof "
            "or show red flags. Return valid JSON matching the schema.",
        ),
        (
            "user",
            "Resume analysis:\n{resume_json}\n\n"
            "Certificate analysis:\n{cert_json}\n\n"
            "GitHub analysis:\n{github_json}",
        ),
    ]
)


def _get_llm() -> ChatOllama:
    return ChatOllama(
        model=os.getenv("OLLAMA_MODEL", "llama3.2:1b"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        temperature=0,
    )


def run_assessment_agent(resume_data: dict, cert_data: dict, github_data: dict) -> dict:
    """Cross-check all 3 agent outputs and produce up to 10 public MCQs plus answer_key."""
    chain = _prompt | _get_llm().with_structured_output(Assessment)
    result: Assessment = chain.invoke(
        {
            "resume_json": json.dumps(resume_data, indent=2),
            "cert_json": json.dumps(cert_data, indent=2),
            "github_json": json.dumps(github_data, indent=2),
        }
    )

    questions = result.questions[:10]
    public_questions: List[dict] = []
    answer_key: Dict[str, Dict[str, str]] = {}

    for idx, question in enumerate(questions, start=1):
        normalized = question.model_copy(update={"id": idx})
        public_questions.append(normalized.model_dump(exclude={"correct_option"}))
        answer_key[str(idx)] = {
            "skill": normalized.skill,
            "correct_option": normalized.correct_option,
        }

    return {
        "count": len(public_questions),
        "public_questions": public_questions,
        "answer_key": answer_key,
    }
