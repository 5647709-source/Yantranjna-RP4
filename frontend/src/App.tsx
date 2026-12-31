import { useCallback, useEffect, useState } from "react";
import { CandidatesDrawer } from "./components/CandidatesDrawer";
import { Header } from "./components/Header";
import { Stepper } from "./components/Stepper";
import { api } from "./lib/api";
import type { AnalyzeResponse, CandidateRecord, GitHubUser, Repo } from "./types";
import { AssessmentView } from "./views/AssessmentView";
import { ResultView } from "./views/ResultView";
import { UploadView } from "./views/UploadView";

type CleanResult = Extract<AnalyzeResponse, { status: "CLEAN" }>;

const AUTH_ERRORS: Record<string, string> = {
  access_denied: "GitHub sign-in was cancelled.",
  invalid_oauth_state: "The sign-in link expired or was opened in another browser. Try signing in again.",
  token_exchange_failed: "GitHub didn't accept the sign-in. Check GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET, and the callback URL.",
  github_user_fetch_failed: "Signed in, but GitHub didn't return your profile. Try again.",
  github_unreachable: "The server couldn't reach GitHub. Check its internet connection.",
};

export default function App() {
  const [user, setUser] = useState<GitHubUser | null>(null);
  const [repos, setRepos] = useState<Repo[]>([]);
  const [reposLoading, setReposLoading] = useState(false);
  const [reposError, setReposError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [disconnecting, setDisconnecting] = useState(false);

  const [analysis, setAnalysis] = useState<CleanResult | null>(null);
  const [record, setRecord] = useState<CandidateRecord | null>(null);
  const [hideName, setHideName] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [uploadKey, setUploadKey] = useState(0);

  const step: 1 | 2 | 3 = record ? 3 : analysis ? 2 : 1;

  // Handle the OAuth redirect (?auth=success / ?auth_error=...) then clean the URL.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const err = params.get("auth_error");
    if (err) setNotice(AUTH_ERRORS[err] ?? `GitHub sign-in failed (${err}).`);
    if (err || params.has("auth")) window.history.replaceState({}, "", window.location.pathname);

    api
      .me()
      .then(setUser)
      .catch((e: Error) => {
        setUser({ authenticated: false, oauth_configured: false });
        setNotice(e.message);
      });
  }, []);

  useEffect(() => {
    if (!user?.authenticated) return;
    setReposLoading(true);
    setReposError(null);
    api
      .repos()
      .then(setRepos)
      .catch((e: Error) => setReposError(e.message))
      .finally(() => setReposLoading(false));
  }, [user?.authenticated]);

  const disconnect = async () => {
    setDisconnecting(true);
    try {
      await api.logout();
    } catch {
      /* session is cleared client-side regardless */
    }
    setUser((u) => ({ authenticated: false, oauth_configured: u?.oauth_configured ?? true }));
    setRepos([]);
    setDisconnecting(false);
  };

  const startOver = () => {
    setAnalysis(null);
    setRecord(null);
    setUploadKey((k) => k + 1);
    window.scrollTo({ top: 0 });
  };

  const openRecord = useCallback((r: CandidateRecord) => {
    setDrawerOpen(false);
    setRecord(r);
    window.scrollTo({ top: 0 });
  }, []);
  const closeDrawer = useCallback(() => setDrawerOpen(false), []);

  return (
    <div className="min-h-screen">
      <Header user={user} onDisconnect={disconnect} onOpenRecords={() => setDrawerOpen(true)} disconnecting={disconnecting} />
      <Stepper current={step} />

      <main className="mx-auto max-w-6xl px-5 pb-20 pt-10 sm:px-8">
        {notice && (
          <div role="alert" className="mb-8 flex items-start justify-between gap-4 rounded-lg border border-ochre/40 bg-ochre-soft px-4 py-3 text-sm">
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice(null)} className="font-semibold text-ochre hover:underline">
              Dismiss
            </button>
          </div>
        )}

        {step === 1 && (
          <UploadView key={uploadKey} user={user} repos={repos} reposLoading={reposLoading} reposError={reposError} onAnalyzed={setAnalysis} />
        )}
        {step === 2 && analysis && (
          <AssessmentView
            sessionId={analysis.session_id}
            questions={analysis.public_questions}
            summary={analysis.preliminary_summary}
            onScored={(r) => {
              setRecord(r);
              window.scrollTo({ top: 0 });
            }}
          />
        )}
        {step === 3 && record && (
          <ResultView record={record} hideName={hideName} onToggleName={() => setHideName((h) => !h)} onStartOver={startOver} />
        )}
      </main>

      <CandidatesDrawer open={drawerOpen} onClose={closeDrawer} onOpenRecord={openRecord} hideNames={hideName} />
    </div>
  );
}
