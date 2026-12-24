import { useEffect, useState, type DragEvent, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Trash2, Upload } from "lucide-react";
import TopBar from "../components/layout/TopBar";
import { Button, ErrorNote, Notice, Panel, RunBadge } from "../components/common/ui";
import * as api from "../services/api";
import type { Health, Project } from "../types";
import { timeAgo } from "../utils/format";

export default function Home() {
  const navigate = useNavigate();
  const [health, setHealth] = useState<Health | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [over, setOver] = useState(false);

  useEffect(() => {
    api.getHealth().then((h) => {
      if (typeof h.model_ready === "boolean") setHealth(h);
      else setError(api.NOT_THE_API);
    }).catch((e) => setError(api.errorMessage(e)));
    api.listProjects().then(setProjects).catch(() => undefined);
  }, []);

  const limits = health?.limits;

  function choose(f: File | undefined) {
    setError("");
    if (!f) return;
    if (!f.name.toLowerCase().endsWith(".zip")) return setError("Choose a .zip file.");
    if (limits && f.size > limits.upload_mb * 1024 * 1024) return setError(`That file is larger than ${limits.upload_mb} MB. Leave out folders such as node_modules and try again.`);
    setFile(f);
  }

  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); if (progress === null) choose(e.dataTransfer.files[0]); };

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setError(""); setProgress(0);
    try {
      const project = await api.uploadProject(file, setProgress);
      await api.startAnalysis(project.id);
      navigate(`/projects/${project.id}/progress`);
    } catch (err) { setError(api.errorMessage(err)); setProgress(null); }
  }

  async function remove(p: Project) {
    if (!window.confirm(`Delete “${p.name}” and its results from RepoMind? This cannot be undone. Your original files are not affected.`)) return;
    try { await api.deleteProject(p.id); setProjects((all) => all.filter((x) => x.id !== p.id)); } catch (e) { setError(api.errorMessage(e)); }
  }

  return (
    <>
      <TopBar />
      <main className="mx-auto max-w-3xl space-y-8 px-4 py-10">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Understand your code. Improve your software.</h1>
          <p className="mt-2 max-w-[62ch] text-muted">Upload a project as a ZIP. RepoMind explains its architecture, finds likely problems and suggests fixes, using a language model that you run yourself. Your code is only read, never run or changed.</p>
        </div>

        {error && <ErrorNote>{error}</ErrorNote>}
        {health && !health.model_ready && (
          <Notice><strong className="font-medium">The language model is not available.</strong> {health.model_problem} You can still upload a project: structure, technologies and rule-based findings work without it.</Notice>
        )}

        <form onSubmit={submit} className="space-y-4">
          <label onDrop={drop} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
            className={`flex cursor-pointer flex-col items-center gap-2 rounded-md border border-dashed bg-white px-4 py-12 text-center focus-within:border-accent ${over ? "border-accent bg-accent/5" : "border-black/20"}`}>
            <Upload size={22} className="text-muted" aria-hidden />
            <span className="font-medium">{file ? file.name : "Drop a project ZIP here, or choose a file"}</span>
            <span className="text-sm text-muted">{file ? `${(file.size / 1024 / 1024).toFixed(1)} MB. Choose again to replace it.` : limits ? `One .zip file, up to ${limits.upload_mb} MB and ${limits.files.toLocaleString("en-US")} files` : "One .zip file"}</span>
            <input type="file" accept=".zip" aria-label="Project ZIP" className="sr-only" disabled={progress !== null} onChange={(e) => choose(e.target.files?.[0])} />
          </label>
          {progress !== null && (
            <div role="status">
              <progress max={100} value={progress} className="w-full" aria-label="Upload progress" />
              <p className="text-sm text-muted">{progress < 100 ? `Uploading… ${progress}%` : "Checking and extracting the archive…"}</p>
            </div>
          )}
          <Button type="submit" loading={progress !== null} disabled={!file}>Start analysis</Button>
        </form>

        <dl className="grid gap-x-8 gap-y-3 text-sm sm:grid-cols-[auto_1fr]">
          <dt className="font-medium">Full analysis</dt><dd className="text-muted">Python, JavaScript and TypeScript</dd>
          <dt className="font-medium">Structure only</dt><dd className="text-muted">Java, HTML, CSS, SQL, configuration files and other languages</dd>
          <dt className="font-medium">Left out</dt><dd className="text-muted">Secret files such as .env, dependency and build folders, media and generated files</dd>
        </dl>

        {projects.length > 0 && (
          <Panel title="Your projects">
            <ul className="-my-2 divide-y divide-line">
              {projects.map((p) => (
                <li key={p.id} className="flex items-center gap-3 py-2.5 text-sm">
                  <Link to={`/projects/${p.id}`} className="min-w-0 truncate font-medium text-accent hover:underline">{p.name}</Link>
                  <RunBadge status={p.analysis_status} />
                  <span className="ml-auto shrink-0 text-xs text-muted">{timeAgo(p.uploaded_at)}</span>
                  <button aria-label={`Delete ${p.name}`} onClick={() => remove(p)} className="rounded p-1.5 text-muted hover:bg-black/[0.04] hover:text-danger"><Trash2 size={14} /></button>
                </li>
              ))}
            </ul>
          </Panel>
        )}
      </main>
    </>
  );
}
