import { useEffect, useState, type ReactNode } from "react";
import { Alert, Check, Eye, EyeOff } from "../components/icons";
import { Guilloche, Seal } from "../components/Seal";
import { cx, formatDate, maskName, scoreTier, tierStyles } from "../lib/format";
import type { CandidateRecord } from "../types";

interface Props {
  record: CandidateRecord;
  hideName: boolean;
  onToggleName: () => void;
  onStartOver: () => void;
}

const SIG_LABELS: Record<string, string> = {
  VALID_SIGNATURE: "Valid, trusted signature",
  INTACT_UNTRUSTED_SIGNATURE: "Signature intact, signer not trusted",
  INVALID_SIGNATURE: "Signature invalid",
  NO_EMBEDDED_SIGNATURE: "No embedded signature",
  SIGNATURE_CHECK_ERROR: "Signature could not be checked",
};

export function ResultView({ record, hideName, onToggleName, onStartOver }: Props) {
  const ev = record.evidence_summary;
  const certVerified = ev.certificate.status === "VERIFIED";
  const skills = Object.entries(record.skill_scores).sort((a, b) => b[1] - a[1]);

  // Bars start empty and fill once on reveal; this is the screen's one orchestrated motion.
  const [filled, setFilled] = useState(false);
  useEffect(() => {
    setFilled(false);
    const id = requestAnimationFrame(() => requestAnimationFrame(() => setFilled(true)));
    return () => cancelAnimationFrame(id);
  }, [record.id]);

  const displayName = hideName ? maskName(record.candidate_name) : record.candidate_name;

  return (
    <div className="space-y-8">
      {/* ---------------------------------------------------------------- record card */}
      <article
        className="relative overflow-hidden rounded-2xl border border-ink/15 bg-white shadow-[0_1px_0_0_var(--color-rule),0_24px_48px_-32px_rgba(23,32,51,0.45)]"
        aria-labelledby="record-name"
      >
        <Guilloche className="pointer-events-none absolute -right-40 -top-40 h-[34rem] w-[34rem] text-seal/20" />
        <div className="pointer-events-none absolute inset-3 rounded-xl border border-seal/20" aria-hidden="true" />

        <div className="relative p-6 sm:p-10">
          <div className="flex flex-wrap items-start justify-between gap-6">
            <div className="min-w-0 max-w-2xl">
              <p className="text-sm text-ink-soft">
                Skill record {record.id}, issued {formatDate(record.created_at)}
              </p>
              <div className="mt-2 flex flex-wrap items-center gap-3">
                <h1 id="record-name" className="text-3xl font-extrabold tracking-tight sm:text-4xl">
                  {displayName}
                </h1>
                <button
                  type="button"
                  onClick={onToggleName}
                  aria-pressed={hideName}
                  className="inline-flex items-center gap-1.5 rounded-full border border-rule bg-paper px-3 py-1 text-xs font-semibold text-ink-soft hover:border-ink-faint hover:text-ink"
                >
                  {hideName ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
                  {hideName ? "Show name" : "Preview privacy mode"}
                </button>
              </div>
              <p className="mt-5 text-xl leading-snug font-medium text-ink sm:text-2xl">{record.one_line_description}</p>
              <p className="mt-3 text-sm text-ink-soft">
                Based on{" "}
                {ev.github.html_url ? (
                  <a href={ev.github.html_url} target="_blank" rel="noreferrer" className="font-semibold text-ink underline decoration-rule underline-offset-4 hover:decoration-ink">
                    {record.github_repo}
                  </a>
                ) : (
                  <span className="font-semibold text-ink">{record.github_repo}</span>
                )}
                , {ev.assessment.correct} of {ev.assessment.total} assessment answers correct.
              </p>
            </div>
            <Seal verified={certVerified && ev.github.red_flags.length === 0} className={cx("h-28 w-28 shrink-0 animate-stamp sm:h-32 sm:w-32", certVerified ? "text-seal" : "text-ochre")} />
          </div>

          {/* skill bars */}
          <h2 className="mt-10 text-lg font-bold">Skill scores</h2>
          <p className="text-sm text-ink-soft">Out of 100: assessment up to 50, GitHub up to 35, verified certificate up to 15.</p>
          <ul className="mt-5 grid gap-x-10 gap-y-6 md:grid-cols-2">
            {skills.map(([skill, score], i) => {
              const tier = tierStyles[scoreTier(score)];
              const b = ev.score_breakdown[skill];
              return (
                <li key={skill}>
                  <div className="flex items-baseline justify-between gap-3">
                    <span className="font-semibold">{skill}</span>
                    <span className="flex items-baseline gap-2">
                      <span className={cx("text-xs font-semibold", tier.text)}>{tier.label}</span>
                      <span className="text-2xl font-extrabold tabular">{score}</span>
                      <span className="text-sm text-ink-faint">/100</span>
                    </span>
                  </div>
                  <div
                    className="mt-2 h-2.5 overflow-hidden rounded-full bg-paper-deep"
                    role="progressbar"
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={score}
                    aria-label={`${skill} score`}
                  >
                    <div
                      className={cx("h-full rounded-full transition-[width] duration-1000 ease-out", tier.bar)}
                      style={{ width: filled ? `${score}%` : "0%", transitionDelay: `${i * 90}ms` }}
                    />
                  </div>
                  {b && (
                    <p className="mt-1.5 text-xs text-ink-soft tabular">
                      Assessment {b.assessment_points}/50 ({b.correct}/{b.questions} correct), GitHub {b.github_points}/35, certificate {b.certificate_points}/15
                    </p>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      </article>

      {/* ---------------------------------------------------------------- evidence + limits */}
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <section aria-labelledby="evidence-heading" className="rounded-2xl border border-rule bg-white/50 p-6 sm:p-8">
          <h2 id="evidence-heading" className="text-lg font-bold">
            What this record shows
          </h2>
          <dl className="mt-5 divide-y divide-rule">
            <EvidenceRow title="Resume" ok>
              <p>
                {ev.resume.filename} claims {ev.resume.claimed_skills.join(", ") || "no listed skills"}.
              </p>
            </EvidenceRow>

            <EvidenceRow title="Certificate" ok={certVerified} warn={!certVerified}>
              <p>
                {certVerified ? "Verified" : "Not verified"}
                {ev.certificate.course_name && <>: {ev.certificate.course_name}</>}
                {ev.certificate.issuer && <> from {ev.certificate.issuer}</>}.
              </p>
              <ul className="mt-2 space-y-1 text-ink-soft">
                <li>{SIG_LABELS[ev.certificate.sig_status] ?? ev.certificate.sig_status}</li>
                {ev.certificate.status_reasons
                  .filter((r) => !r.startsWith("Signature check") && !r.startsWith("Embedded PDF signature"))
                  .map((r) => (
                    <li key={r}>{r}</li>
                  ))}
              </ul>
            </EvidenceRow>

            <EvidenceRow title="GitHub" ok={ev.github.red_flags.length === 0} warn={ev.github.red_flags.length > 0}>
              {ev.github.project_summary && <p>{ev.github.project_summary}</p>}
              <p className="mt-1 text-ink-soft">
                {ev.github.commit_count} recent commits. Skills seen in code: {ev.github.verified_skills.join(", ") || "none detected"}.
              </p>
              {ev.github.red_flags.length > 0 && (
                <ul className="mt-2 space-y-1">
                  {ev.github.red_flags.map((f) => (
                    <li key={f} className="text-ochre">
                      {f}
                    </li>
                  ))}
                </ul>
              )}
            </EvidenceRow>

            <EvidenceRow title="Assessment" ok={ev.assessment.correct >= ev.assessment.total / 2} warn={ev.assessment.correct < ev.assessment.total / 2}>
              <p>
                {ev.assessment.correct} of {ev.assessment.total} questions answered correctly, generated from gaps between the claims and the evidence.
              </p>
            </EvidenceRow>
          </dl>
        </section>

        <section aria-labelledby="limits-heading" className="rounded-2xl bg-ink p-6 text-paper sm:p-8">
          <h2 id="limits-heading" className="text-lg font-bold">
            What this does not prove
          </h2>
          <p className="mt-4 leading-relaxed text-paper/85">{record.limitations}</p>
          <ul className="mt-5 space-y-3 border-t border-paper/15 pt-5 text-sm leading-relaxed text-paper/70">
            <li>Scores cover one repository and a 10-question assessment, not day-to-day job performance.</li>
            <li>The assessment was taken unsupervised, so it can't confirm who answered it.</li>
            <li>Skills not listed here weren't assessed. A missing skill is not evidence against it.</li>
          </ul>
        </section>
      </div>

      <div className="flex flex-wrap items-center gap-4">
        <button type="button" onClick={onStartOver} className="rounded-lg bg-ink px-6 py-3 font-semibold text-paper hover:bg-ink/90">
          Verify another submission
        </button>
        <p className="text-sm text-ink-soft">This record is saved and listed under Verified records.</p>
      </div>
    </div>
  );
}

function EvidenceRow({ title, ok, warn, children }: { title: string; ok?: boolean; warn?: boolean; children: ReactNode }) {
  return (
    <div className="flex gap-4 py-4 first:pt-0 last:pb-0">
      <span
        className={cx(
          "mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full",
          warn ? "bg-ochre-soft text-ochre" : ok ? "bg-seal-soft text-seal" : "bg-paper-deep text-ink-faint",
        )}
        aria-hidden="true"
      >
        {warn ? <Alert className="h-3.5 w-3.5" /> : <Check className="h-3.5 w-3.5" />}
      </span>
      <div className="min-w-0 text-sm leading-relaxed">
        <dt className="font-bold">{title}</dt>
        <dd className="mt-1">{children}</dd>
      </div>
    </div>
  );
}
