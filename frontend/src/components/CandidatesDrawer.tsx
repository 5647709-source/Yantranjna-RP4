import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { cx, formatDate, maskName, scoreTier, tierStyles } from "../lib/format";
import type { CandidateRecord } from "../types";
import { Close, Spinner } from "./icons";

interface Props {
  open: boolean;
  onClose: () => void;
  onOpenRecord: (record: CandidateRecord) => void;
  hideNames: boolean;
}

export function CandidatesDrawer({ open, onClose, onOpenRecord, hideNames }: Props) {
  const [records, setRecords] = useState<CandidateRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setRecords(null);
    api.candidates().then(setRecords).catch((e: Error) => setError(e.message));
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-40 flex justify-end" role="dialog" aria-modal="true" aria-labelledby="drawer-heading">
      <button type="button" className="absolute inset-0 bg-ink/40" onClick={onClose} aria-label="Close verified records" tabIndex={-1} />
      <aside className="relative flex h-full w-full max-w-md animate-drawer flex-col bg-paper shadow-2xl">
        <div className="flex items-center justify-between border-b border-rule px-6 py-5">
          <div>
            <h2 id="drawer-heading" className="text-lg font-bold">
              Recent verified records
            </h2>
            <p className="text-sm text-ink-soft">Saved records, newest first.</p>
          </div>
          <button ref={closeRef} type="button" onClick={onClose} className="rounded-md p-2 hover:bg-paper-deep" aria-label="Close">
            <Close className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-4">
          {error && <p className="rounded-lg bg-wax-soft p-3 text-sm text-wax">{error}</p>}
          {!records && !error && (
            <p className="flex items-center gap-2 text-sm text-ink-soft">
              <Spinner className="h-4 w-4" /> Loading records…
            </p>
          )}
          {records?.length === 0 && (
            <p className="text-sm text-ink-soft">No verified records yet. Complete an assessment to create the first one.</p>
          )}
          <ul className="space-y-3">
            {records?.map((r) => {
              const entries = Object.entries(r.skill_scores).sort((a, b) => b[1] - a[1]);
              return (
                <li key={r.id}>
                  <button
                    type="button"
                    onClick={() => onOpenRecord(r)}
                    className="w-full rounded-xl border border-rule bg-white/60 p-4 text-left transition-colors hover:border-ink-faint hover:bg-white"
                  >
                    <div className="flex items-baseline justify-between gap-3">
                      <span className="font-semibold">{hideNames ? maskName(r.candidate_name) : r.candidate_name}</span>
                      <span className="shrink-0 text-xs text-ink-faint">Record {r.id}</span>
                    </div>
                    <p className="mt-0.5 truncate text-sm text-ink-soft">{r.github_repo}</p>
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {entries.slice(0, 4).map(([skill, score]) => (
                        <span key={skill} className={cx("rounded px-2 py-0.5 text-xs font-semibold tabular", tierStyles[scoreTier(score)].chip)}>
                          {skill} {score}
                        </span>
                      ))}
                    </div>
                    <p className="mt-2 text-xs text-ink-faint">{formatDate(r.created_at)}</p>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      </aside>
    </div>
  );
}
