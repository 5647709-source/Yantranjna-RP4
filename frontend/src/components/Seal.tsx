import { useMemo } from "react";

/**
 * Banknote-style guilloche rosette: overlapping epitrochoid curves.
 * The security-document pattern is what makes a Yatranjna record look like a record.
 */
export function Guilloche({ className = "", rings = 18 }: { className?: string; rings?: number }) {
  const paths = useMemo(() => {
    const out: string[] = [];
    const cx = 200;
    const cy = 200;
    for (let k = 0; k < rings; k++) {
      const R = 120 + k * 3.2;
      const r = 26 + (k % 4) * 3;
      const d = 34 + k * 1.4;
      const phase = (k / rings) * Math.PI * 0.5;
      let path = "";
      for (let i = 0; i <= 720; i++) {
        const t = (i / 720) * Math.PI * 2;
        const x = cx + (R - r) * Math.cos(t) + d * Math.cos(((R - r) / r) * t + phase) * 0.35;
        const y = cy + (R - r) * Math.sin(t) - d * Math.sin(((R - r) / r) * t + phase) * 0.35;
        path += `${i === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
      }
      out.push(path);
    }
    return out;
  }, [rings]);

  return (
    <svg viewBox="0 0 400 400" className={className} aria-hidden="true">
      {paths.map((d, i) => (
        <path key={i} d={d} fill="none" stroke="currentColor" strokeWidth="0.45" />
      ))}
    </svg>
  );
}

/** Circular verification seal, stamped once when a record is revealed. */
export function Seal({ verified, className = "" }: { verified: boolean; className?: string }) {
  const label = verified ? "YATRANJNA VERIFIED RECORD  " : "YATRANJNA PARTIAL RECORD  ";
  return (
    <svg viewBox="0 0 120 120" className={className} role="img" aria-label={verified ? "Verified record seal" : "Partially verified record seal"}>
      <defs>
        <path id="seal-circle" d="M60 60 m-44 0 a44 44 0 1 1 88 0 a44 44 0 1 1 -88 0" />
      </defs>
      <circle cx="60" cy="60" r="57" fill="none" stroke="currentColor" strokeWidth="2" />
      <circle cx="60" cy="60" r="52" fill="none" stroke="currentColor" strokeWidth="0.8" strokeDasharray="1.5 2.5" />
      <circle cx="60" cy="60" r="34" fill="none" stroke="currentColor" strokeWidth="1.2" />
      <text fontSize="9.2" fontWeight="700" letterSpacing="2.6" fill="currentColor">
        <textPath href="#seal-circle">{label.repeat(2)}</textPath>
      </text>
      {verified ? (
        <path d="M46 61l9 9 19-21" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
      ) : (
        <path d="M60 46v18M60 74v.5" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" />
      )}
    </svg>
  );
}
