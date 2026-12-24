import { useState } from "react";
import { RefreshCw } from "lucide-react";
import { Button, Code, ErrorNote, Muted, Notice, Rich, SecondaryButton, SourceTag } from "./common/ui";
import { errorMessage, requestSuggestion } from "../services/api";
import type { Suggestion } from "../types";

interface Props { findingId: string; suggestion: Suggestion | undefined; onReady: (s: Suggestion) => void }

/** The example fix of one finding, or the button that asks for it. It is only ever shown, never applied. */
export default function FixPanel({ findingId, suggestion, onReady }: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function ask(regenerate: boolean) {
    setBusy(true); setError("");
    try { onReady(await requestSuggestion(findingId, regenerate)); } catch (e) { setError(errorMessage(e)); }
    setBusy(false);
  }

  if (!suggestion) {
    return (
      <div className="space-y-2">
        {error && <ErrorNote>{error}</ErrorNote>}
        <Button loading={busy} onClick={() => ask(false)}>{busy ? "Writing an example fix…" : "Suggest a fix"}</Button>
        <Muted>{busy ? "Your local model is working. This can take a minute or more." : "Your local model drafts an example. Your project is not changed."}</Muted>
      </div>
    );
  }
  const s = suggestion;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-semibold">{s.complete ? "Suggested fix" : "Partial example"}</h3><SourceTag source="model" />
        <SecondaryButton className="ml-auto" disabled={busy} onClick={() => ask(true)}><RefreshCw size={13} className={busy ? "animate-spin" : ""} /> {busy ? "Writing…" : "Try again"}</SecondaryButton>
      </div>
      {error && <ErrorNote>{error}</ErrorNote>}
      {s.warnings.map((w) => <Notice key={w}>{w}</Notice>)}
      <div className="grid gap-3 xl:grid-cols-2">
        <Code title="Original" code={s.original_code} start={s.original_start ?? 1} />
        {s.suggested_code && <Code title="Suggested" code={s.suggested_code} copy />}
      </div>
      <dl className="max-w-[75ch] space-y-3 text-sm">
        <Row label="What changes">{s.explanation}</Row>
        <Row label="Why it is better">{s.why_better}</Row>
        <Row label="Imports and packages needed">{s.imports.join(", ") || "None listed"}</Row>
        {s.assumptions.length > 0 && <Row label="Assumptions and limits">{s.assumptions.join("\n")}</Row>}
      </dl>
      <Muted>This code has not been run or tested. Review it, adapt it and apply it yourself.</Muted>
    </div>
  );
}

function Row({ label, children }: { label: string; children: string }) {
  return children ? <div><dt className="font-medium">{label}</dt><dd className="whitespace-pre-line text-muted"><Rich>{children}</Rich></dd></div> : null;
}
