import { cx } from "../lib/format";
import { Check } from "./icons";

const STEPS = ["Connect & upload", "Skill assessment", "Verified skill card"];

export function Stepper({ current }: { current: 1 | 2 | 3 }) {
  return (
    <nav aria-label="Progress" className="mx-auto max-w-6xl px-5 pt-8 sm:px-8">
      <ol className="flex items-center gap-2 sm:gap-4">
        {STEPS.map((label, i) => {
          const n = i + 1;
          const done = n < current;
          const active = n === current;
          return (
            <li key={label} className="flex flex-1 items-center gap-2 sm:gap-4" aria-current={active ? "step" : undefined}>
              <span
                className={cx(
                  "grid h-8 w-8 shrink-0 place-items-center rounded-full border-2 text-sm font-bold tabular transition-colors duration-300",
                  done && "border-seal bg-seal text-paper",
                  active && "border-ink bg-ink text-paper",
                  !done && !active && "border-rule text-ink-faint",
                )}
              >
                {done ? <Check className="h-4 w-4" /> : n}
              </span>
              <span className={cx("hidden text-sm font-semibold sm:block", active ? "text-ink" : done ? "text-seal" : "text-ink-faint")}>
                {label}
              </span>
              {n < STEPS.length && (
                <span className={cx("h-0.5 flex-1 rounded transition-colors duration-500", done ? "bg-seal" : "bg-rule")} />
              )}
            </li>
          );
        })}
      </ol>
      <p className="mt-3 text-sm font-semibold text-ink sm:hidden">
        Step {current} of 3: {STEPS[current - 1]}
      </p>
    </nav>
  );
}
