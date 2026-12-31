import { useEffect, useState } from "react";
import { cx } from "../lib/format";
import { Check, Spinner } from "./icons";

const STAGES = [
  { title: "Sentinel security scan", detail: "Checking file types, size, and hidden instructions in your documents and README." },
  { title: "Parallel evidence analysis", detail: "Reading your resume, checking the certificate, and reviewing the repository at the same time." },
  { title: "Generating assessment", detail: "Writing 10 questions aimed at the skills your evidence doesn't fully cover yet." },
];

/**
 * The analysis is a single API request, so stage progress here is paced by elapsed time.
 * The last stage stays active until the server actually responds.
 */
export function PipelineProgress() {
  const [stage, setStage] = useState(0);

  useEffect(() => {
    const timers = [window.setTimeout(() => setStage(1), 2500), window.setTimeout(() => setStage(2), 14000)];
    return () => timers.forEach(clearTimeout);
  }, []);

  return (
    <div role="status" aria-live="polite" className="rounded-2xl border border-rule bg-white/60 p-6 sm:p-8">
      <p className="font-bold">Verifying your evidence</p>
      <p className="mt-1 text-sm text-ink-soft">This usually takes under a minute with a local model. Keep this tab open.</p>
      <ol className="mt-6 space-y-5">
        {STAGES.map((s, i) => {
          const done = i < stage;
          const active = i === stage;
          return (
            <li key={s.title} className="flex gap-4">
              <span
                className={cx(
                  "mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-full border-2 text-xs font-bold transition-colors duration-300",
                  done && "border-seal bg-seal text-paper",
                  active && "border-ink text-ink",
                  !done && !active && "border-rule text-ink-faint",
                )}
              >
                {done ? <Check className="h-3.5 w-3.5" /> : active ? <Spinner className="h-4 w-4" /> : i + 1}
              </span>
              <div>
                <p className={cx("font-semibold", !done && !active && "text-ink-faint")}>{s.title}</p>
                {active && <p className="mt-0.5 max-w-prose text-sm text-ink-soft">{s.detail}</p>}
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
