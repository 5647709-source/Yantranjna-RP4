import base64
import os
from typing import Dict, List, Optional

import requests
from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field


class GitHubAnalysis(BaseModel):
    verified_skills: List[str] = Field(
        default_factory=list, description="Skills clearly demonstrated in the repo"
    )
    project_summary: str = Field(
        default="", description="1-line summary of what the project actually does"
    )
    red_flags: List[str] = Field(
        default_factory=list,
        description="e.g., single-commit dump, empty README, API fetch errors",
    )


_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Analyze this GitHub repository independently based strictly on the provided "
            "languages, commit history, README, and any fetch errors. Do not invent skills "
            "or claims that are not supported by the repository evidence.",
        ),
        (
            "user",
            "Languages (bytes): {languages}\n"
            "Commit count: {commit_count}\n"
            "Recent commits: {commits}\n"
            "Fetch errors: {fetch_errors}\n"
            "README:\n{readme}",
        ),
    ]
)


def _get_llm() -> ChatOllama:
    return ChatOllama(
        model=os.getenv("OLLAMA_MODEL", "llama3.2:1b"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        temperature=0,
    )


def fetch_repo_data(owner: str, repo: str, token: Optional[str] = None) -> dict:
    """Fetch languages, recent commits, and README from GitHub REST API without faking data."""
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "VERITY-App",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    base = f"https://api.github.com/repos/{owner}/{repo}"
    languages: Dict[str, int] = {}
    commits: List[str] = []
    readme_full = ""
    fetch_errors: List[str] = []

    try:
        lang_res = requests.get(f"{base}/languages", headers=headers, timeout=10)
        if lang_res.status_code == 200 and isinstance(lang_res.json(), dict):
            languages = lang_res.json()
        else:
            fetch_errors.append(f"GitHub languages API returned HTTP {lang_res.status_code}")
    except requests.RequestException as exc:
        fetch_errors.append(f"GitHub languages API error: {exc.__class__.__name__}")

    try:
        commits_res = requests.get(f"{base}/commits?per_page=10", headers=headers, timeout=10)
        if commits_res.status_code == 200 and isinstance(commits_res.json(), list):
            for entry in commits_res.json():
                if isinstance(entry, dict) and isinstance(entry.get("commit"), dict):
                    message = entry["commit"].get("message", "")
                    if message:
                        commits.append(message.splitlines()[0])
        else:
            fetch_errors.append(f"GitHub commits API returned HTTP {commits_res.status_code}")
    except requests.RequestException as exc:
        fetch_errors.append(f"GitHub commits API error: {exc.__class__.__name__}")

    try:
        readme_res = requests.get(f"{base}/readme", headers=headers, timeout=10)
        if readme_res.status_code == 200:
            payload = readme_res.json()
            if isinstance(payload, dict) and payload.get("content"):
                readme_full = base64.b64decode(payload["content"]).decode(
                    "utf-8", errors="ignore"
                )
        elif readme_res.status_code == 404:
            fetch_errors.append("GitHub README not found (HTTP 404)")
        else:
            fetch_errors.append(f"GitHub README API returned HTTP {readme_res.status_code}")
    except requests.RequestException as exc:
        fetch_errors.append(f"GitHub README API error: {exc.__class__.__name__}")

    return {
        "languages": languages,
        "commit_count": len(commits),
        "commits": commits,
        "readme_full": readme_full,
        "readme": readme_full[:3000],
        "fetch_errors": fetch_errors,
    }


def run_github_agent(repo_data: dict) -> GitHubAnalysis:
    """Analyze fetched GitHub repository data independently (in parallel with Agent 1 & 2)."""
    fetch_errors: List[str] = list(repo_data.get("fetch_errors") or [])

    chain = _prompt | _get_llm().with_structured_output(GitHubAnalysis)
    analysis: GitHubAnalysis = chain.invoke(
        {
            "languages": repo_data.get("languages", {}),
            "commit_count": repo_data.get("commit_count", 0),
            "commits": repo_data.get("commits", []),
            "fetch_errors": fetch_errors,
            "readme": repo_data.get("readme", ""),
        }
    )

    merged_flags = list(analysis.red_flags)
    existing_lower = {flag.lower() for flag in merged_flags}
    for err in fetch_errors:
        if err.lower() not in existing_lower:
            merged_flags.append(err)
            existing_lower.add(err.lower())

    return analysis.model_copy(update={"red_flags": merged_flags})
