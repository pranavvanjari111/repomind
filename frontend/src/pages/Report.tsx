import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Download } from "lucide-react";
import { useAnalysis } from "../components/layout/ProjectLayout";
import Diagram from "../components/common/Diagram";
import { LevelBadge, Muted, PageTitle, Rich, SourceTag } from "../components/common/ui";
import { reportUrl } from "../services/api";

const AI = () => <SourceTag source="model" />;

function Section({ title, more, children }: { title: string; more?: string; children: ReactNode }) {
  return (
    <section className="space-y-3 border-t border-line pt-5 text-sm leading-6">
      <div className="flex items-baseline justify-between gap-4"><h2 className="text-base font-semibold">{title}</h2>{more && <Link to={`../${more}`} className="shrink-0 text-sm text-accent hover:underline">Details</Link>}</div>
      {children}
    </section>
  );
}

/** The consolidated report. The Markdown download holds the same content in full detail. */
export default function Report() {
  const { project, run, result: { scan, architecture: a, coverage, limitations }, findings, recommendations, suggestions } = useAnalysis();
  const titles = new Map(findings.map((f) => [f.id, f.title]));
  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle title="Final report">A summary of every section. The download contains the full detail, including evidence and code.</PageTitle>
        <a href={reportUrl(project.id)} download className="inline-flex items-center gap-2 rounded-md bg-accent px-3.5 py-2 text-sm font-medium text-white hover:bg-accent-hover"><Download size={14} /> Download Markdown</a>
      </div>
      <article className="space-y-6 rounded-md border border-line bg-white p-5 md:p-8 [&>section:first-of-type]:border-0 [&>section:first-of-type]:pt-0">
        <Section title="Project overview">
          <p className="max-w-[75ch] whitespace-pre-line">{a.overview || "The model did not provide an overview."} {a.overview && <AI />}</p>
          <p className="text-muted">{project.name}, analysed {new Date(run.completed_at ?? run.started_at).toLocaleDateString()} with {run.model}. {scan.file_count} files scanned, {coverage.rule_checked.length} checked by rules, {coverage.model_reviewed.length} read by the model.</p>
        </Section>
        <Section title="Technology stack" more="stack">
          <p>{scan.technologies.filter((t) => t.group !== "Libraries").map((t) => t.name).join(", ") || "No known technologies were detected."}</p>
        </Section>
        <Section title="Architecture" more="architecture">
          {a.description && <p className="max-w-[75ch] whitespace-pre-line"><Rich>{a.description}</Rich> <AI /></p>}
          {a.components.length > 0 && <ul className="max-w-[75ch] list-disc space-y-1 pl-5">{a.components.map((c) => <li key={c.name}><strong className="font-medium">{c.name}:</strong> <Rich>{c.responsibility}</Rich> <AI /></li>)}</ul>}
          {a.diagram ? <Diagram source={a.diagram} /> : <Muted>{a.diagram_note}</Muted>}
        </Section>
        <Section title="Project structure" more="structure">
          <p>{scan.folder_count} folders and {scan.file_count} files with {scan.total_lines.toLocaleString("en-US")} lines of text. Entry points: {scan.entry_points.map((e) => e.path).join(", ") || "none found"}.</p>
        </Section>
        <Section title="Important findings" more="findings">
          {findings.length === 0 ? <Muted>No problems were found. This does not prove that there are none.</Muted> : (
            <ul className="space-y-1.5">{findings.slice(0, 10).map((f) => <li key={f.id} className="flex items-start gap-2"><span className="w-16 shrink-0"><LevelBadge level={f.severity} /></span><span className="min-w-0"><Rich>{f.title}</Rich> <span className="break-all font-mono text-xs text-muted">{f.file}{f.line_start ? `:${f.line_start}` : ""}</span> <SourceTag source={f.source} /></span></li>)}</ul>
          )}
          {findings.length > 10 && <Muted>And {findings.length - 10} more.</Muted>}
        </Section>
        <Section title="Recommendations" more="recommendations">
          {recommendations.length === 0 ? <Muted>None.</Muted> : <ul className="space-y-2">{recommendations.map((r) => <li key={r.id} className="flex items-start gap-2"><span className="w-16 shrink-0"><LevelBadge level={r.priority} /></span><span><strong className="font-medium"><Rich>{r.title}</Rich>.</strong> <Rich>{r.improvement}</Rich> <SourceTag source={r.source} /></span></li>)}</ul>}
        </Section>
        <Section title="Suggested fixes" more="suggestions">
          {suggestions.length === 0 ? <Muted>No example fixes were generated.</Muted> : <ul className="list-disc space-y-1 pl-5">{suggestions.map((s) => <li key={s.finding_id}>{titles.get(s.finding_id)}: <Rich>{s.explanation}</Rich> <span className="break-all font-mono text-xs text-muted">{s.file}</span> <AI /></li>)}</ul>}
        </Section>
        <Section title="Limits of this analysis"><ul className="max-w-[80ch] list-disc space-y-1 pl-5 text-muted">{limitations.map((x) => <li key={x}>{x}</li>)}</ul></Section>
      </article>
    </>
  );
}
