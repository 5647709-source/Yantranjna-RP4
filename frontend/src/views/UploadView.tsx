import { useState } from "react";
import { FileDrop } from "../components/FileDrop";
import { GitHubConnect } from "../components/GitHubConnect";
import { Spinner } from "../components/icons";
import { PipelineProgress } from "../components/PipelineProgress";
import { QuarantineAlert } from "../components/QuarantineAlert";
import { api } from "../lib/api";
import type { AnalyzeResponse, GitHubUser, Repo } from "../types";

interface Props {
  user: GitHubUser | null;
  repos: Repo[];
  reposLoading: boolean;
  reposError: string | null;
  onAnalyzed: (result: Extract<AnalyzeResponse, { status: "CLEAN" }>) => void;
}

export function UploadView({ user, repos, reposLoading, reposError, onAnalyzed }: Props) {
  const [repo, setRepo] = useState<Repo | null>(null);
  const [resume, setResume] = useState<File | null>(null);
  const [certificate, setCertificate] = useState<File | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [quarantine, setQuarantine] = useState<string[] | null>(null);

  const signedIn = !!user?.authenticated;
  const missing = [!signedIn && "sign in with GitHub", signedIn && !repo && "pick a repository", !resume && "add your resume", !certificate && "add your certificate"].filter(Boolean) as string[];

  const run = async () => {
    if (!repo || !resume || !certificate) return;
    setRunning(true);
    setError(null);
    try {
      const result = await api.analyze(resume, certificate, repo);
      if (result.status === "QUARANTINE") setQuarantine(result.reasons);
      else onAnalyzed(result);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRunning(false);
    }
  };

  if (quarantine) {
    return (
      <QuarantineAlert
        reasons={quarantine}
        onReset={() => {
          setQuarantine(null);
          setResume(null);
          setCertificate(null);
        }}
      />
    );
  }
  if (running) return <PipelineProgress />;

  return (
    <div>
      <div className="max-w-2xl">
        <h1 className="text-3xl font-extrabold leading-tight tracking-tight sm:text-[2.6rem]">
          Show what you can do, without oversharing.
        </h1>
        <p className="mt-3 text-lg leading-relaxed text-ink-soft">
          Bring a resume, one certificate, and one repository. Yatranjna checks them against each other, gives you a short
          assessment, and issues a skill record you control.
        </p>
      </div>

      <div className="mt-10 grid gap-6 lg:grid-cols-[1.15fr_1fr]">
        <GitHubConnect user={user} repos={repos} reposLoading={reposLoading} reposError={reposError} selected={repo} onSelect={setRepo} />
        <div className="flex flex-col gap-4">
          <FileDrop title="Resume" hint="PDF, up to 5 MB." file={resume} onFile={setResume} />
          <FileDrop title="Certificate" hint="Signed PDFs verify best." file={certificate} onFile={setCertificate} />
          <p className="text-sm leading-relaxed text-ink-soft">
            Files are stored on the Yatranjna server only to produce your record. They are scanned for scripts and
            hidden instructions before any AI model reads them.
          </p>
        </div>
      </div>

      {error && (
        <p role="alert" className="mt-6 rounded-lg border border-wax/40 bg-wax-soft px-4 py-3 text-sm text-wax">
          {error}
        </p>
      )}

      <div className="mt-8 flex flex-col items-start gap-3 sm:flex-row sm:items-center">
        <button
          type="button"
          onClick={run}
          disabled={missing.length > 0 || running}
          className="inline-flex items-center gap-2 rounded-lg bg-ink px-7 py-3.5 font-semibold text-paper shadow-[0_2px_0_0_var(--color-seal)] transition-all hover:-translate-y-0.5 disabled:translate-y-0 disabled:cursor-not-allowed disabled:opacity-40 disabled:shadow-none"
        >
          {running && <Spinner className="h-4 w-4" />}
          Analyze &amp; verify evidence
        </button>
        {missing.length > 0 && <p className="text-sm text-ink-soft">To continue, {missing.join(", ")}.</p>}
      </div>
    </div>
  );
}
