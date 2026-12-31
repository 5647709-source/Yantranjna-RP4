import type { AnalyzeResponse, CandidateRecord, GitHubUser, OptionKey, Repo } from "../types";

const configuredBase = (import.meta.env.VITE_API_BASE_URL ?? "").trim().replace(/\/$/, "");
export const API_BASE = configuredBase || (import.meta.env.DEV ? "http://localhost:8000" : "");

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { credentials: "include", ...init });
  } catch {
    const target = API_BASE || window.location.origin;
    throw new ApiError(0, `Can't reach the Yatranjna API at ${target}. Check that the backend is running.`);
  }
  if (!res.ok) {
    let message = `Request failed with HTTP ${res.status}.`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  loginUrl: `${API_BASE}/api/auth/github/login`,
  me: () => request<GitHubUser>("/api/auth/github/me"),
  repos: () => request<Repo[]>("/api/auth/github/repos"),
  logout: () => request<{ authenticated: false }>("/api/auth/logout", { method: "POST" }),
  analyze: (resume: File, certificate: File, repo: Repo) => {
    const form = new FormData();
    form.append("resume", resume);
    form.append("certificate", certificate);
    form.append("github_owner", repo.owner);
    form.append("github_repo", repo.name);
    return request<AnalyzeResponse>("/api/analyze", { method: "POST", body: form });
  },
  submitAssessment: (sessionId: string, answers: Record<string, OptionKey>) =>
    request<CandidateRecord>("/api/submit-assessment", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, user_answers: answers }),
    }),
  candidates: () => request<CandidateRecord[]>("/api/candidates"),
  candidate: (id: number) => request<CandidateRecord>(`/api/candidates/${id}`),
};
