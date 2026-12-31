import { useEffect, useState } from "react";
import { Spinner } from "../components/icons";
import { api } from "../lib/api";
import { cx } from "../lib/format";
import type { CandidateRecord, OptionKey, PreliminarySummary, Question } from "../types";

interface Props {
  sessionId: string;
  questions: Question[];
  summary: PreliminarySummary;
  onScored: (record: CandidateRecord) => void;
}

const difficultyStyle = {
  easy: "text-seal bg-seal-soft",
  medium: "text-ochre bg-ochre-soft",
  hard: "text-wax bg-wax-soft",
} as const;

export function AssessmentView({ sessionId, questions, summary, onScored }: Props) {
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<string, OptionKey>>({});
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const q = questions[index];
  const answeredCount = Object.keys(answers).length;
  const allAnswered = answeredCount === questions.length;
  const isLast = index === questions.length - 1;

  const choose = (key: OptionKey) => setAnswers((a) => ({ ...a, [q.id]: key }));

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (submitting || (e.target as HTMLElement).tagName === "INPUT") return;
      const k = e.key.toUpperCase();
      if (["A", "B", "C", "D"].includes(k)) choose(k as OptionKey);
      if (e.key === "ArrowRight" && !isLast) setIndex((i) => i + 1);
      if (e.key === "ArrowLeft" && index > 0) setIndex((i) => i - 1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const submit = async () => {
    setSubmitting(true);
    setError(null);
    try {
      onScored(await api.submitAssessment(sessionId, answers));
    } catch (e) {
      setError((e as Error).message);
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl">
      <div className="rounded-xl border border-rule bg-white/50 px-4 py-3 text-sm text-ink-soft">
        Evidence collected for <span className="font-semibold text-ink">{summary.github.repo}</span>. The certificate is{" "}
        <span className={cx("font-semibold", summary.certificate.status === "VERIFIED" ? "text-seal" : "text-ochre")}>
          {summary.certificate.status === "VERIFIED" ? "verified" : "unverified"}
        </span>
        . Answer each question on your own. You can submit once.
      </div>

      <div className="mt-8 flex items-center justify-between text-sm">
        <span className="font-semibold tabular">
          Question {index + 1} of {questions.length}
        </span>
        <span className="text-ink-soft tabular">{answeredCount} answered</span>
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-paper-deep" aria-hidden="true">
        <div className="h-full rounded-full bg-ink transition-[width] duration-300" style={{ width: `${(answeredCount / questions.length) * 100}%` }} />
      </div>

      <section key={q.id} className="mt-8" aria-labelledby={`q-${q.id}`}>
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-md bg-ink px-2.5 py-1 text-xs font-semibold text-paper">{q.skill}</span>
          <span className={cx("rounded-md px-2.5 py-1 text-xs font-semibold capitalize", difficultyStyle[q.difficulty])}>{q.difficulty}</span>
        </div>
        <h2 id={`q-${q.id}`} className="mt-4 text-xl font-bold leading-snug sm:text-2xl">
          {q.question}
        </h2>

        <div role="radiogroup" aria-labelledby={`q-${q.id}`} className="mt-6 space-y-3">
          {q.options.map((opt) => {
            const selected = answers[q.id] === opt.key;
            return (
              <button
                key={opt.key}
                type="button"
                role="radio"
                aria-checked={selected}
                onClick={() => choose(opt.key)}
                className={cx(
                  "flex w-full items-start gap-4 rounded-xl border-2 p-4 text-left transition-colors",
                  selected ? "border-ink bg-white" : "border-rule bg-white/40 hover:border-ink-faint hover:bg-white/80",
                )}
              >
                <span
                  className={cx(
                    "grid h-7 w-7 shrink-0 place-items-center rounded-md text-sm font-bold transition-colors",
                    selected ? "bg-ink text-paper" : "bg-paper-deep text-ink-soft",
                  )}
                >
                  {opt.key}
                </span>
                <span className="pt-0.5 leading-relaxed">{opt.text}</span>
              </button>
            );
          })}
        </div>
      </section>

      <nav className="mt-8 flex flex-wrap justify-center gap-1.5" aria-label="Jump to question">
        {questions.map((qq, i) => (
          <button
            key={qq.id}
            type="button"
            onClick={() => setIndex(i)}
            aria-label={`Question ${i + 1}${answers[qq.id] ? ", answered" : ""}`}
            aria-current={i === index ? "true" : undefined}
            className={cx(
              "h-2.5 w-6 rounded-full transition-colors",
              i === index ? "bg-ink" : answers[qq.id] ? "bg-seal" : "bg-rule hover:bg-ink-faint",
            )}
          />
        ))}
      </nav>

      {error && (
        <p role="alert" className="mt-6 rounded-lg border border-wax/40 bg-wax-soft px-4 py-3 text-sm text-wax">
          {error}
        </p>
      )}

      <div className="mt-8 flex items-center justify-between gap-3 border-t border-rule pt-6">
        <button
          type="button"
          onClick={() => setIndex((i) => i - 1)}
          disabled={index === 0}
          className="rounded-lg px-4 py-2.5 font-semibold text-ink-soft hover:bg-paper-deep disabled:invisible"
        >
          Previous
        </button>
        {isLast || allAnswered ? (
          <button
            type="button"
            onClick={submit}
            disabled={!allAnswered || submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-ink px-6 py-3 font-semibold text-paper hover:bg-ink/90 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {submitting && <Spinner className="h-4 w-4" />}
            {submitting ? "Scoring your evidence…" : allAnswered ? "Submit assessment" : `Answer ${questions.length - answeredCount} more to submit`}
          </button>
        ) : (
          <button
            type="button"
            onClick={() => setIndex((i) => i + 1)}
            className="rounded-lg border-2 border-ink px-6 py-2.5 font-semibold hover:bg-ink hover:text-paper"
          >
            Next
          </button>
        )}
      </div>
      {isLast === false && allAnswered && (
        <p className="mt-3 text-right text-xs text-ink-faint">All questions answered. You can still review before submitting.</p>
      )}
    </div>
  );
}
