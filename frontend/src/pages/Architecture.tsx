import { useAnalysis } from "../components/layout/ProjectLayout";
import Diagram from "../components/common/Diagram";
import FileLink from "../components/FileLink";
import { Muted, PageTitle, Rich, Panel, SourceTag } from "../components/common/ui";

const KIND = { imports: "imports", http: "calls over HTTP", database: "uses database" };

export default function Architecture() {
  const { result: { architecture: a, scan } } = useAnalysis();
  const ai = <SourceTag source="model" />;
  const folders = new Set(scan.folders.map((f) => f.path));
  return (
    <>
      <PageTitle title="Architecture">The diagram, relationships and routes are read from the code. Text marked AI is the model's explanation.</PageTitle>
      <Panel title="Module diagram">
        {a.diagram ? <><Diagram source={a.diagram} /><p className="mt-4 text-xs text-muted">{a.diagram_note}</p></> : <Muted>{a.diagram_note}</Muted>}
      </Panel>
      <Panel title="How the parts fit together" aside={a.description && ai}>
        {a.description ? <p className="max-w-[75ch] whitespace-pre-line text-sm leading-6"><Rich>{a.description}</Rich></p> : <Muted>The model did not provide an explanation.</Muted>}
      </Panel>
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Panel title="Main components" aside={a.components.length > 0 && ai}>
          {a.components.length === 0 ? <Muted>No components were identified.</Muted> : (
            <ul className="space-y-4">
              {a.components.map((c) => (
                <li key={c.name} className="text-sm">
                  <h3 className="font-medium">{c.name}</h3>
                  <p className="text-muted"><Rich>{c.responsibility}</Rich></p>
                  <p className="mt-1 flex flex-wrap gap-x-3">{c.files.map((f) => folders.has(f) ? <span key={f} className="font-mono text-xs">{f}/</span> : <FileLink key={f} path={f} />)}</p>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title="What happens when it runs" aside={a.flow.length > 0 && ai}>
          {a.flow.length === 0 ? <Muted>The execution flow could not be established.</Muted> : <ol className="list-decimal space-y-2 pl-5 text-sm">{a.flow.map((step, i) => <li key={i}><Rich>{step}</Rich></li>)}</ol>}
          {scan.entry_points.length > 0 && <div className="mt-4 border-t border-line pt-3 text-sm"><h3 className="font-medium">Entry points</h3><ul className="mt-1 space-y-1">{scan.entry_points.map((e) => <li key={e.path}><FileLink path={e.path} /> <span className="text-xs text-muted">{e.reason}</span></li>)}</ul></div>}
        </Panel>
      </div>
      {a.links.length > 0 && (
        <Panel title="Module relationships">
          <div className="-m-4 max-h-96 overflow-auto">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-white text-xs text-muted"><tr>{["Module", "Relationship", "Module", "Example"].map((h, i) => <th key={i} className="border-b border-line px-4 py-2 font-medium">{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-line">
                {a.links.map((l) => {
                  const at = l.example.lastIndexOf(":");
                  return <tr key={l.source + l.target + l.kind}><td className="px-4 py-2 font-mono text-xs">{l.source}</td><td className="whitespace-nowrap px-4 py-2 text-muted">{KIND[l.kind]}{l.count > 1 && ` (${l.count}×)`}</td><td className="px-4 py-2 font-mono text-xs">{l.target}</td><td className="px-4 py-2"><FileLink path={l.example.slice(0, at)} line={Number(l.example.slice(at + 1))} /></td></tr>;
                })}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
      {scan.routes.length > 0 && (
        <Panel title={`API routes (${scan.routes.length})`}>
          <p className="mb-3 text-xs text-muted">Paths as written in each file. Prefixes added elsewhere are not included.</p>
          <div className="max-h-80 overflow-auto"><table className="text-left text-sm"><tbody>
            {scan.routes.map((r, i) => <tr key={i}><td className="py-1 pr-4 font-mono text-xs font-medium">{r.method}</td><td className="py-1 pr-8 font-mono text-xs">{r.path}</td><td className="py-1"><FileLink path={r.file} line={r.line} /></td></tr>)}
          </tbody></table></div>
        </Panel>
      )}
      {a.unknowns.length > 0 && <Panel title="Could not be determined" aside={ai}><ul className="list-disc space-y-1 pl-5 text-sm text-muted">{a.unknowns.map((u, i) => <li key={i}>{u}</li>)}</ul></Panel>}
    </>
  );
}
