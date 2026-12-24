import { useAnalysis } from "../components/layout/ProjectLayout";
import FileLink from "../components/FileLink";
import { LevelBadge, Muted, PageTitle, Rich, SourceTag } from "../components/common/ui";

export default function Recommendations() {
  const { recommendations, result } = useAnalysis();
  const files = new Set(result.scan.files.map((f) => f.path));
  return (
    <>
      <PageTitle title="Recommendations">What to improve, the most important first.</PageTitle>
      {recommendations.length === 0 && <Muted>There are no recommendations.</Muted>}
      {recommendations.map((r) => (
        <article key={r.id} className="rounded-md border border-line bg-white p-4">
          <div className="flex flex-wrap items-center gap-2">
            <LevelBadge level={r.priority} /><h2 className="font-medium"><Rich>{r.title}</Rich></h2><SourceTag source={r.source} />
            <span className="ml-auto text-xs text-muted">Effort: {r.complexity}</span>
          </div>
          <div className="mt-3 grid gap-x-8 gap-y-3 text-sm md:grid-cols-2">
            <dl className="space-y-3">
              <div><dt className="font-medium">Now</dt><dd className="break-words text-muted"><Rich>{r.current_situation}</Rich></dd></div>
              <div><dt className="font-medium">Improvement</dt><dd className="text-muted"><Rich>{r.improvement}</Rich></dd></div>
              <div><dt className="font-medium">Why</dt><dd className="text-muted"><Rich>{r.reason}</Rich></dd></div>
            </dl>
            <div className="space-y-3">
              {r.steps.length > 0 && <div><h3 className="font-medium">Steps</h3><ol className="mt-1 list-decimal space-y-1 pl-5 text-muted">{r.steps.map((s, i) => <li key={i}><Rich>{s}</Rich></li>)}</ol></div>}
              {r.related.length > 0 && <div><h3 className="font-medium">Related</h3><p className="flex flex-col gap-0.5">{r.related.map((p) => files.has(p) ? <FileLink key={p} path={p} /> : <span key={p} className="font-mono text-xs text-muted">{p}/</span>)}</p></div>}
            </div>
          </div>
        </article>
      ))}
    </>
  );
}
