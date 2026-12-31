export interface GitHubUser {
  authenticated: boolean;
  oauth_configured: boolean;
  username?: string;
  avatar_url?: string;
  name?: string | null;
}

export interface Repo {
  id: number;
  full_name: string;
  owner: string;
  name: string;
  private: boolean;
  description: string | null;
  language: string | null;
  updated_at: string | null;
  html_url: string;
}

export type OptionKey = "A" | "B" | "C" | "D";

export interface Question {
  id: string;
  skill: string;
  question: string;
  options: { key: OptionKey; text: string }[];
  difficulty: "easy" | "medium" | "hard";
}

export interface PreliminarySummary {
  candidate_name: string;
  claimed_skills: string[];
  certificate: { status: "VERIFIED" | "UNVERIFIED"; issuer: string | null; course_name: string | null };
  github: { repo: string; project_summary: string; verified_skills: string[]; red_flags: string[] };
}

export type AnalyzeResponse =
  | { status: "QUARANTINE"; reasons: string[] }
  | {
      status: "CLEAN";
      session_id: string;
      public_questions: Question[];
      preliminary_summary: PreliminarySummary;
    };

export interface SkillBreakdown {
  assessment_points: number;
  github_points: number;
  certificate_points: number;
  questions: number;
  correct: number;
}

export interface EvidenceSummary {
  resume: { filename: string; claimed_skills: string[]; projects: { name: string; description: string }[] };
  certificate: {
    status: "VERIFIED" | "UNVERIFIED";
    issuer: string | null;
    course_name: string | null;
    issue_date: string | null;
    sig_status: string;
    url_live: boolean;
    verification_url: string | null;
    name_match: boolean;
    status_reasons: string[];
  };
  github: {
    repo: string;
    html_url: string | null;
    project_summary: string;
    verified_skills: string[];
    red_flags: string[];
    languages: Record<string, number>;
    commit_count: number;
  };
  assessment: { correct: number; total: number };
  score_breakdown: Record<string, SkillBreakdown>;
}

export interface CandidateRecord {
  id: number;
  session_id: string;
  candidate_name: string;
  resume_filename: string;
  resume_path: string;
  github_repo: string;
  one_line_description: string;
  limitations: string;
  skill_scores: Record<string, number>;
  evidence_summary: EvidenceSummary;
  created_at: string | null;
}
