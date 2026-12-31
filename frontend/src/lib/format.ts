export type Tier = "strong" | "partial" | "limited";

export function scoreTier(score: number): Tier {
  if (score >= 75) return "strong";
  if (score >= 50) return "partial";
  return "limited";
}

export const tierStyles: Record<Tier, { bar: string; text: string; chip: string; label: string }> = {
  strong: { bar: "bg-seal", text: "text-seal", chip: "bg-seal-soft text-seal", label: "Strong evidence" },
  partial: { bar: "bg-ochre", text: "text-ochre", chip: "bg-ochre-soft text-ochre", label: "Partial evidence" },
  limited: { bar: "bg-wax", text: "text-wax", chip: "bg-wax-soft text-wax", label: "Limited evidence" },
};

/** "Jane Doe" -> "J••• D••" */
export function maskName(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .map((part) => part[0] + "•".repeat(Math.max(2, Math.min(part.length - 1, 4))))
    .join(" ");
}

export function formatDate(iso: string | null): string {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function cx(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(" ");
}
