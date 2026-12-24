import { useEffect, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { Check, Copy, Loader2 } from "lucide-react";
import type { RunStatus, Source } from "../../types";

export function Button({ loading, children, className = "", ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { loading?: boolean }) {
  return (
    <button {...rest} disabled={rest.disabled || loading}
      className={`inline-flex items-center justify-center gap-2 rounded-md bg-accent px-3.5 py-2 text-sm font-medium text-white hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-60 ${className}`}>
      {loading && <Loader2 size={14} className="animate-spin" />}
      {children}
    </button>
  );
}

export const secondaryClass = "inline-flex items-center justify-center gap-2 rounded-md border border-line bg-white px-3 py-1.5 text-sm hover:bg-black/[0.03] disabled:opacity-60";

export function SecondaryButton({ children, className = "", ...rest }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button {...rest} className={`${secondaryClass} ${className}`}>{children}</button>;
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return <p role="alert" className="rounded-md border border-danger/30 bg-danger/5 px-3 py-2 text-sm text-danger">{children}</p>;
}

export function Notice({ children }: { children: ReactNode }) {
  return <div className="rounded-md border border-warn/30 bg-warn/5 px-3 py-2 text-sm text-warn">{children}</div>;
}

export function Panel({ title, aside, children }: { title?: ReactNode; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="min-w-0 rounded-md border border-line bg-white">
      {title && (
        <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <h2 className="text-sm font-semibold">{title}</h2>{aside}
        </div>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export function PageTitle({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div>
      <h1 className="text-xl font-semibold">{title}</h1>
      {children && <p className="mt-1 max-w-[70ch] text-sm text-muted">{children}</p>}
    </div>
  );
}

/** Text in which `backticks` become inline code. Everything else stays plain text. */
export function Rich({ children }: { children: string }) {
  return <>{children.split(/`([^`\n]+)`/).map((part, i) => (i % 2 ? <code key={i} className="rounded bg-black/[0.05] px-1 font-mono text-[0.9em]">{part}</code> : part))}</>;
}

export const Muted = ({ children }: { children: ReactNode }) => <p className="text-sm text-muted">{children}</p>;
export const Spinner = () => <Loader2 size={18} className="animate-spin text-muted" aria-label="Loading" />;

const TONE: Record<string, string> = {
  Critical: "border-danger bg-danger text-white", High: "border-danger/30 bg-danger/5 text-danger",
  Medium: "border-warn/30 bg-warn/5 text-warn", Low: "border-line text-ink", Informational: "border-line text-muted",
};
/** Severity of a finding or priority of a recommendation. */
export function LevelBadge({ level }: { level: string }) {
  return <span className={`inline-block shrink-0 rounded border px-1.5 py-0.5 text-xs font-medium ${TONE[level] ?? "border-line"}`}>{level === "Informational" ? "Info" : level}</span>;
}

/** Says where a statement comes from, so AI text is never mistaken for a verified fact. */
export function SourceTag({ source }: { source: Source }) {
  return source === "model"
    ? <span title="Written by the local language model. Check it against the code." className="shrink-0 rounded bg-accent/10 px-1.5 py-0.5 text-xs font-medium text-accent">AI</span>
    : <span title="Found by a fixed rule, without the language model" className="shrink-0 rounded bg-black/[0.05] px-1.5 py-0.5 text-xs text-muted">Rule</span>;
}

export const RUN_LABEL: Record<RunStatus, string> = {
  queued: "Waiting", running: "Analysing", completed: "Completed", partial: "Partly completed", failed: "Failed", cancelled: "Stopped",
};
export function RunBadge({ status }: { status: RunStatus | null }) {
  if (!status) return <span className="text-xs text-muted">Not analysed</span>;
  const tone = status === "completed" ? "text-ok" : status === "failed" ? "text-danger" : status === "partial" ? "text-warn" : "text-muted";
  return <span className={`text-xs font-medium ${tone}`}>{RUN_LABEL[status]}</span>;
}

export function CopyButton({ text, label = "Copy code" }: { text: string; label?: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  useEffect(() => {
    if (state === "idle") return;
    const t = setTimeout(() => setState("idle"), 2000);
    return () => clearTimeout(t);
  }, [state]);
  return (
    <button onClick={() => navigator.clipboard.writeText(text).then(() => setState("copied"), () => setState("failed"))}
      className="inline-flex items-center gap-1.5 rounded border border-line bg-white px-2 py-1 text-xs hover:bg-black/[0.03]">
      {state === "copied" ? <Check size={12} /> : <Copy size={12} />}
      <span aria-live="polite">{state === "copied" ? "Copied" : state === "failed" ? "Select and copy manually" : label}</span>
    </button>
  );
}

interface CodeProps { code: string; start?: number | null; highlight?: [number, number]; title?: string; copy?: boolean; tall?: boolean }

/** Read-only code. `start` turns on line numbers; `highlight` marks a range of them. */
export function Code({ code, start, highlight, title, copy, tall }: CodeProps) {
  return (
    <div className="min-w-0 overflow-hidden rounded-md border border-line">
      {(title || copy) && (
        <div className="flex items-center justify-between gap-2 border-b border-line bg-canvas px-3 py-1.5">
          <span className="min-w-0 truncate text-xs font-medium">{title}</span>{copy && <CopyButton text={code} />}
        </div>
      )}
      <pre tabIndex={0} aria-label={title ?? "Code"} className={`overflow-auto bg-white py-2 font-mono text-xs leading-5 ${tall ? "max-h-[70vh]" : "max-h-96"}`}>
        {start ? (
          <code className="block w-max min-w-full">
            {code.split("\n").map((line, i) => {
              const n = start + i;
              const marked = highlight && n >= highlight[0] && n <= highlight[1];
              return (
                <span key={n} data-line={n} className={`block pr-3 ${marked ? "bg-warn/10" : ""}`}>
                  <span className="mr-3 inline-block w-10 select-none text-right text-muted/70">{n}</span>{line || " "}
                </span>
              );
            })}
          </code>
        ) : <code className="block w-max min-w-full px-3">{code}</code>}
      </pre>
    </div>
  );
}
