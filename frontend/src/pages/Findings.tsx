import { useEffect, useRef } from "react";
import { useSearchParams } from "react-router-dom";
import { ChevronDown, ChevronRight } from "lucide-react";
import { useAnalysis } from "../components/layout/ProjectLayout";
import FileLink from "../components/FileLink";
import FixPanel from "../components/FixPanel";
import { Code, LevelBadge, Muted, PageTitle, Rich, SourceTag } from "../components/common/ui";
import type { Finding } from "../types";

const SEVERITIES = ["Critical", "High", "Medium", "Low", "Informational"];

export default function Findings() {
  const { findings } = useAnalysis();
  const [params, setParams] = useSearchParams();
  const severity = params.get("severity") ?? "", category = params.get("category") ?? "", open = params.get("open");
  const set = (key: string, value: string) => setParams((p) => { if (value) p.set(key, value); else p.delete(key); return p; }, { replace: true });
  const shown = findings.filter((f) => (!severity || f.severity === severity) && (!category || f.category === category));
  const count = (key: "severity" | "category", value: string) => findings.filter((f) => f[key] === value).length;
  const select = "rounded-md border border-line bg-white px-2.5 py-1.5 text-sm";
  return (
    <>
      <PageTitle title="Code findings">Possible problems from reading the code. Nothing was run, so check each one before you act on it.</PageTitle>
      <div className="flex flex-wrap items-center gap-3">
        <select aria-label="Severity" value={severity} onChange={(e) => set("severity", e.target.value)} className={select}>
          <option value="">All severities</option>{SEVERITIES.filter((s) => count("severity", s)).map((s) => <option key={s} value={s}>{s} ({count("severity", s)})</option>)}
        </select>
        <select aria-label="Category" value={category} onChange={(e) => set("category", e.target.value)} className={select}>
          <option value="">All categories</option>{[...new Set(findings.map((f) => f.category))].sort().map((c) => <option key={c} value={c}>{c} ({count("category", c)})</option>)}
        </select>
        <span className="text-sm text-muted" role="status">{shown.length} of {findings.length} shown</span>
      </div>
      {shown.length === 0 ? <Muted>{findings.length ? "No findings match these filters." : "No problems were found. This does not prove that there are none."}</Muted> : (
        <ul className="divide-y divide-line rounded-md border border-line bg-white">
          {shown.map((f) => <Row key={f.id} finding={f} open={open === f.id} toggle={() => set("open", open === f.id ? "" : f.id)} />)}
        </ul>
      )}
    </>
  );
}

function Row({ finding: f, open, toggle }: { finding: Finding; open: boolean; toggle: () => void }) {
  const { suggestions, addSuggestion } = useAnalysis();
  const item = useRef<HTMLLIElement>(null);
  // Only when the page was opened through a link to this finding.
  useEffect(() => { if (open) item.current?.scrollIntoView?.({ block: "nearest" }); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <li ref={item}>
      <button onClick={toggle} aria-expanded={open} className="flex w-full items-start gap-3 px-4 py-3 text-left hover:bg-black/[0.02]">
        <span className="mt-0.5 text-muted">{open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}</span>
        <span className="w-16 shrink-0"><LevelBadge level={f.severity} /></span>
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2 text-sm font-medium"><Rich>{f.title}</Rich><SourceTag source={f.source} /></span>
          <span className="block break-all font-mono text-xs text-muted">{f.file}{f.line_start ? `:${f.line_start}` : ""}</span>
          {!open && <span className="mt-0.5 block truncate text-sm text-muted"><Rich>{f.description}</Rich></span>}
        </span>
        <span className="hidden shrink-0 text-xs text-muted sm:block">{f.category}</span>
      </button>
      {open && (
        <div className="space-y-4 border-t border-line px-4 py-4 sm:pl-11">
          <p className="text-xs text-muted">{f.kind} · {f.category} · Confidence: {f.confidence} · <FileLink path={f.file} line={f.line_start} /></p>
          <dl className="max-w-[75ch] space-y-3 text-sm">
            <div><dt className="font-medium">Problem</dt><dd className="whitespace-pre-line text-muted"><Rich>{f.description}</Rich></dd></div>
            <div><dt className="font-medium">Why it matters</dt><dd className="whitespace-pre-line text-muted"><Rich>{f.why_it_matters || "Not stated"}</Rich></dd></div>
            <div><dt className="font-medium">Next step</dt><dd className="whitespace-pre-line text-muted"><Rich>{f.next_step || "Not stated"}</Rich></dd></div>
          </dl>
          {f.evidence && <Code title="Evidence" code={f.evidence} start={f.line_start ?? undefined} />}
          <div className="border-t border-line pt-4"><FixPanel findingId={f.id} suggestion={suggestions.find((s) => s.finding_id === f.id)} onReady={addSuggestion} /></div>
        </div>
      )}
    </li>
  );
}
