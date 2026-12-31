import { Alert } from "./icons";

export function QuarantineAlert({ reasons, onReset }: { reasons: string[]; onReset: () => void }) {
  return (
    <section role="alert" className="rounded-2xl border-2 border-wax/50 bg-wax-soft p-6 sm:p-8" aria-labelledby="q-heading">
      <div className="flex items-start gap-4">
        <Alert className="mt-0.5 h-7 w-7 shrink-0 text-wax" />
        <div className="min-w-0">
          <h2 id="q-heading" className="text-xl font-bold text-wax">
            Submission held for human review
          </h2>
          <p className="mt-2 max-w-prose text-sm leading-relaxed text-ink">
            The security scan found problems before any AI model saw your files. Nothing was scored. The submission
            was logged so a reviewer can check it manually.
          </p>
          <h3 className="mt-5 text-sm font-bold">What was found</h3>
          <ul className="mt-2 space-y-2">
            {reasons.map((r) => (
              <li key={r} className="rounded-lg bg-white/70 px-3 py-2 text-sm leading-snug text-ink">
                {r}
              </li>
            ))}
          </ul>
          <p className="mt-5 max-w-prose text-sm text-ink-soft">
            If this is a mistake, fix the file (for example, re-export the PDF without scripts or hidden text) and
            submit again.
          </p>
          <button
            type="button"
            onClick={onReset}
            className="mt-5 rounded-lg bg-ink px-5 py-2.5 text-sm font-semibold text-paper hover:bg-ink/90"
          >
            Start a new submission
          </button>
        </div>
      </div>
    </section>
  );
}
