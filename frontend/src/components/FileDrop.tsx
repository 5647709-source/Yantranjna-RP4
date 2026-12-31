import { useRef, useState } from "react";
import { cx } from "../lib/format";
import { Close, Doc } from "./icons";

const MAX_BYTES = 5 * 1024 * 1024;

async function validatePdf(file: File): Promise<string | null> {
  if (!file.name.toLowerCase().endsWith(".pdf") && file.type !== "application/pdf") return "Choose a PDF file.";
  if (file.size === 0) return "This file is empty.";
  if (file.size > MAX_BYTES) return `This file is ${(file.size / 1024 / 1024).toFixed(1)} MB. The limit is 5 MB.`;
  const head = new Uint8Array(await file.slice(0, 5).arrayBuffer());
  if (String.fromCharCode(...head) !== "%PDF-") return "This file isn't a valid PDF.";
  return null;
}

interface Props {
  title: string;
  hint: string;
  file: File | null;
  onFile: (file: File | null) => void;
}

export function FileDrop({ title, hint, file, onFile }: Props) {
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const accept = async (f: File | undefined) => {
    if (!f) return;
    const problem = await validatePdf(f);
    setError(problem);
    onFile(problem ? null : f);
  };

  if (file) {
    return (
      <div className="flex items-center gap-4 rounded-xl border border-seal/40 bg-seal-soft/60 p-4">
        <Doc className="h-8 w-8 shrink-0 text-seal" />
        <div className="min-w-0 flex-1">
          <p className="text-xs font-semibold text-seal">{title}</p>
          <p className="truncate font-semibold">{file.name}</p>
          <p className="text-xs text-ink-soft tabular">{(file.size / 1024).toFixed(0)} KB, PDF</p>
        </div>
        <button
          type="button"
          onClick={() => onFile(null)}
          className="rounded-md p-2 text-ink-soft hover:bg-white hover:text-wax"
          aria-label={`Remove ${title.toLowerCase()}`}
        >
          <Close className="h-4 w-4" />
        </button>
      </div>
    );
  }

  return (
    <div>
      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          void accept(e.dataTransfer.files[0]);
        }}
        className={cx(
          "flex w-full items-center gap-4 rounded-xl border-2 border-dashed p-5 text-left transition-colors",
          dragging ? "border-seal bg-seal-soft/50" : error ? "border-wax/60 bg-wax-soft/40" : "border-rule hover:border-ink-faint hover:bg-white/50",
        )}
      >
        <Doc className={cx("h-8 w-8 shrink-0", dragging ? "text-seal" : "text-ink-faint")} />
        <span>
          <span className="block font-semibold">{title}</span>
          <span className="block text-sm text-ink-soft">
            {dragging ? "Drop to attach" : "Drag a PDF here or click to browse."} {hint}
          </span>
        </span>
      </button>
      <input
        ref={inputRef}
        type="file"
        accept="application/pdf,.pdf"
        className="sr-only"
        tabIndex={-1}
        onChange={(e) => {
          void accept(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
      {error && (
        <p role="alert" className="mt-2 text-sm font-medium text-wax">
          {error}
        </p>
      )}
    </div>
  );
}
