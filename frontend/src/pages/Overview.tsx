import { Link, useNavigate } from "react-router-dom";
import { useState } from "react";
import { useAnalysis } from "../components/layout/ProjectLayout";
import { ErrorNote, LevelBadge, Muted, Notice, PageTitle, Rich, Panel, RUN_LABEL, SecondaryButton, SourceTag } from "../components/common/ui";
import { errorMessage, startAnalysis } from "../services/api";

export default function Overview() {
  const { project, run, result, findings, recommendations } = useAnalysis();
  const navigate = useNavigate();
  const [error, setError] = useState("");
  const { scan, architecture, coverage } = result;
  const numbers: [string, number][] = [
    ["Files scanned", scan.file_count], ["Files checked by rules", coverage.rule_checked.length], ["Files read by the model", coverage.model_reviewed.length],
    ["Findings", findings.length], ["Recommendations", recommendations.length],
  ];
  const again = () => startAnalysis(project.id).then(() => navigate(`/projects/${project.id}/progress`)).catch((e) => setError(errorMessage(e)));
  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle title={project.name}>{RUN_LABEL[run.status]} · {new Date(run.completed_at ?? run.started_at).toLocaleString()} · {run.model}</PageTitle>
        <SecondaryButton onClick={again}>Analyse again</SecondaryButton>
      </div>
      {error && <ErrorNote>{error}</ErrorNote>}
      {run.status !== "completed" && (
        <Notice>
          <p className="font-medium">{run.status === "partial" ? "Some parts of this analysis are missing." : "These are the results of an earlier analysis."}</p>
          {run.status === "partial" && <ul className="mt-1 list-disc pl-5">{run.stages.filter((s) => s.status === "partial").map((s) => <li key={s.key}>{s.label}: {s.detail}</li>)}</ul>}
        </Notice>
      )}
      <Panel title="What it does" aside={architecture.overview && <SourceTag source="model" />}>
        {architecture.overview ? <p className="max-w-[75ch] whitespace-pre-line text-sm leading-6"><Rich>{architecture.overview}</Rich></p> : <Muted>No description is available, because the model did not provide one.</Muted>}
      </Panel>
      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-md border border-line bg-line sm:grid-cols-5">
        {numbers.map(([label, value]) => <div key={label} className="flex flex-col-reverse justify-end bg-white p-4 last:col-span-2 sm:last:col-span-1"><dt className="text-xs text-muted">{label}</dt><dd className="text-xl font-semibold">{value.toLocaleString("en-US")}</dd></div>)}
      </dl>
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Panel title="Languages and frameworks">
          <dl className="space-y-3 text-sm">
            <div><dt className="font-medium">Languages</dt><dd className="text-muted">{scan.languages.map((l) => `${l.name} (${l.lines.toLocaleString("en-US")} lines)`).join(", ") || "None recognised"}</dd></div>
            <div><dt className="font-medium">Frameworks</dt><dd className="text-muted">{scan.technologies.filter((t) => t.framework).map((t) => t.name).join(", ") || "None detected"}</dd></div>
          </dl>
        </Panel>
        <Panel title="Look at these first" aside={findings.length > 0 && <Link to="findings" className="text-sm text-accent hover:underline">All findings</Link>}>
          {findings.length === 0 ? <Muted>No problems were found. This does not prove that there are none.</Muted> : (
            <ul className="space-y-2.5">
              {findings.slice(0, 5).map((f) => (
                <li key={f.id} className="flex items-start gap-2 text-sm">
                  <LevelBadge level={f.severity} />
                  <div className="min-w-0"><Link to={`findings?open=${f.id}`} className="hover:text-accent hover:underline"><Rich>{f.title}</Rich></Link><p className="truncate font-mono text-xs text-muted" title={f.file}>{f.file}</p></div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
      <Panel title="Limits of this analysis">
        <ul className="max-w-[80ch] list-disc space-y-1.5 pl-5 text-sm text-muted">
          {result.limitations.map((x) => <li key={x}>{x}</li>)}
          <li>{result.source_unchanged ? "The uploaded files were compared before and after the analysis and are unchanged." : "The stored files changed during the analysis. Upload the project again."}</li>
        </ul>
      </Panel>
    </>
  );
}
