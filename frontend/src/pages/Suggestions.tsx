import { Link } from "react-router-dom";
import { useAnalysis } from "../components/layout/ProjectLayout";
import FileLink from "../components/FileLink";
import FixPanel from "../components/FixPanel";
import { LevelBadge, Muted, PageTitle, Rich, Panel } from "../components/common/ui";

export default function Suggestions() {
  const { suggestions, findings, addSuggestion } = useAnalysis();
  const ready = findings.filter((f) => suggestions.some((s) => s.finding_id === f.id));
  const rest = findings.filter((f) => !ready.includes(f));
  return (
    <>
      <PageTitle title="Code suggestions">Example fixes to review and apply yourself. RepoMind never changes your project.</PageTitle>
      {ready.length === 0 && <Muted>No example fixes yet. Choose a finding below to request one.</Muted>}
      {ready.map((f) => (
        <Panel key={f.id} title={<Rich>{f.title}</Rich>} aside={<LevelBadge level={f.severity} />}>
          <p className="mb-4 max-w-[75ch] text-sm text-muted"><Rich>{f.description}</Rich> <FileLink path={f.file} line={f.line_start} /></p>
          <FixPanel findingId={f.id} suggestion={suggestions.find((s) => s.finding_id === f.id)} onReady={addSuggestion} />
        </Panel>
      ))}
      {rest.length > 0 && (
        <Panel title="Findings without an example fix">
          <ul className="max-h-96 space-y-2 overflow-auto text-sm">
            {rest.map((f) => <li key={f.id} className="flex items-start gap-2"><span className="w-16 shrink-0"><LevelBadge level={f.severity} /></span><span className="min-w-0"><Link to={`../findings?open=${f.id}`} className="hover:text-accent hover:underline"><Rich>{f.title}</Rich></Link> <span className="break-all font-mono text-xs text-muted">{f.file}</span></span></li>)}
          </ul>
        </Panel>
      )}
    </>
  );
}
