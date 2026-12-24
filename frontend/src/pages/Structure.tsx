import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useAnalysis } from "../components/layout/ProjectLayout";
import FileLink from "../components/FileLink";
import FileTree from "../components/workspace/FileTree";
import { Code, ErrorNote, LevelBadge, Muted, PageTitle, Rich, Panel, Spinner } from "../components/common/ui";
import * as api from "../services/api";
import type { FileView, TreeEntry } from "../types";

export default function Structure() {
  const { project, result, findings } = useAnalysis();
  const [params, setParams] = useSearchParams();
  const path = params.get("file"), line = Number(params.get("line")) || null;
  const [tree, setTree] = useState<{ entries: TreeEntry[]; truncated: boolean } | null>(null);
  const [error, setError] = useState("");
  const counts = useMemo(() => {
    const map = new Map<string, number>();
    findings.forEach((f) => map.set(f.file, (map.get(f.file) ?? 0) + 1));
    return map;
  }, [findings]);

  useEffect(() => { api.getTree(project.id).then(setTree).catch((e) => setError(api.errorMessage(e))); }, [project.id]);

  return (
    <>
      <PageTitle title="Project structure">Select a file to see its contents and what was found in it. Numbers show findings per file.</PageTitle>
      {error && <ErrorNote>{error}</ErrorNote>}
      <div className="grid items-start gap-5 lg:grid-cols-[17rem_minmax(0,1fr)]">
        <Panel title="Files">
          <div className="-mx-2 max-h-[70vh] overflow-auto">
            {tree ? <FileTree entries={tree.entries} selected={path} counts={counts} onSelect={(p) => setParams({ file: p })} /> : !error && <Spinner />}
            {tree?.truncated && <Muted>Only the first {tree.entries.length} entries are shown.</Muted>}
          </div>
        </Panel>
        {path ? <FileDetails key={path} path={path} line={line} /> : <Folders />}
      </div>
      {result.scan.excluded.length > 0 && (
        <Panel title="Left out of the analysis">
          <ul className="max-h-60 space-y-1 overflow-auto text-sm">{result.scan.excluded.map((x, i) => <li key={i}><span className="break-all font-mono text-xs">{x.path}</span> <span className="text-muted">{x.reason}</span></li>)}</ul>
        </Panel>
      )}
    </>
  );
}

function Folders() {
  const { result: { scan, architecture } } = useAnalysis();
  const notes = new Map(architecture.folders.map((f) => [f.path, f.explanation]));
  const rows = scan.folders.filter((f) => f.path.split("/").length <= 3 && (notes.has(f.path) || f.role));
  return (
    <Panel title="Folders">
      {rows.length === 0 ? <Muted>No folder has a well-known name or an explanation. Select a file to look inside.</Muted> : (
        <dl className="space-y-2.5 text-sm">
          {rows.map((f) => (
            <div key={f.path}><dt className="font-mono text-xs font-medium">{f.path}/</dt>
              <dd className="text-muted">{notes.get(f.path) ? `${notes.get(f.path)} (AI)` : `${f.role}, judging by its name`}</dd></div>
          ))}
        </dl>
      )}
    </Panel>
  );
}

function FileDetails({ path, line }: { path: string; line: number | null }) {
  const { project, result, findings } = useAnalysis();
  const [file, setFile] = useState<FileView | null>(null);
  const [error, setError] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const info = result.scan.files.find((f) => f.path === path);
  const mine = findings.filter((f) => f.file === path);
  const uses = result.scan.imports.filter((e) => e.source === path);
  const usedBy = result.scan.imports.filter((e) => e.target === path);
  const parts = result.architecture.components.filter((c) => c.files.includes(path));
  const review = result.coverage.model_reviewed.find((f) => f.path === path);
  const why = result.coverage.not_reviewed.find((f) => f.path === path)?.reason;

  useEffect(() => { api.getFile(project.id, path).then(setFile).catch((e) => setError(api.errorMessage(e))); }, [project.id, path]);
  useEffect(() => {
    const target = line && box.current?.querySelector<HTMLElement>(`[data-line="${line}"]`), scroller = target && target.closest("pre");
    if (target && scroller) scroller.scrollTop = target.offsetTop - scroller.offsetTop - 80;
  }, [file, line]);

  return (
    <div className="min-w-0 space-y-5">
      <Panel title={<span className="break-all font-mono text-xs">{path}</span>}>
        <dl className="space-y-3 text-sm">
          {info && <div><dt className="font-medium">About</dt><dd className="text-muted">{[info.language, `${info.lines} lines`, info.kind].filter(Boolean).join(" · ")}</dd></div>}
          {parts.length > 0 && <div><dt className="font-medium">Part of (AI)</dt><dd className="text-muted">{parts.map((c) => `${c.name}: ${c.responsibility}`).join("\n")}</dd></div>}
          {info && info.symbols.length > 0 && <div><dt className="font-medium">Defines</dt><dd className="break-words font-mono text-xs text-muted">{info.symbols.join(", ")}</dd></div>}
          {uses.length > 0 && <div><dt className="font-medium">Imports</dt><dd className="flex flex-wrap gap-x-4">{uses.map((e) => <FileLink key={e.target} path={e.target} />)}</dd></div>}
          {usedBy.length > 0 && <div><dt className="font-medium">Used by</dt><dd className="flex flex-wrap gap-x-4">{usedBy.map((e) => <FileLink key={e.source} path={e.source} line={e.line} />)}</dd></div>}
          {(review || why) && <div><dt className="font-medium">Model review</dt><dd className="text-muted">{review ? review.reviewed_lines < review.lines ? `Lines 1–${review.reviewed_lines} of ${review.lines} were read` : "The whole file was read" : why}</dd></div>}
          <div><dt className="font-medium">Findings</dt><dd>{mine.length === 0 ? <span className="text-muted">None</span> : (
            <ul className="mt-1 space-y-1.5">{mine.map((f) => <li key={f.id} className="flex items-center gap-2"><LevelBadge level={f.severity} /><Link to={`../findings?open=${f.id}`} className="hover:text-accent hover:underline"><Rich>{f.title}</Rich></Link>{f.line_start && <span className="text-xs text-muted">line {f.line_start}</span>}</li>)}</ul>
          )}</dd></div>
        </dl>
      </Panel>
      {error ? <ErrorNote>{error}</ErrorNote> : !file ? <Spinner /> : file.content === null ? <Muted>{file.note}. Its contents are not shown.</Muted>
        : <div ref={box}><Code title="Contents" code={file.content.replace(/\n$/, "")} start={1} highlight={line ? [line, line] : undefined} tall /></div>}
    </div>
  );
}
