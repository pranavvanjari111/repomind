import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AlertTriangle, Check, Circle, Loader2, Minus, X } from "lucide-react";
import TopBar from "../components/layout/TopBar";
import { Button, ErrorNote, Panel, SecondaryButton, secondaryClass } from "../components/common/ui";
import * as api from "../services/api";
import type { Project, Run, Stage, StageStatus } from "../types";

const ICON: Record<StageStatus, JSX.Element> = {
  pending: <Circle size={16} className="text-line" />, running: <Loader2 size={16} className="animate-spin text-accent" />,
  done: <Check size={16} className="text-ok" />, partial: <AlertTriangle size={16} className="text-warn" />,
  failed: <X size={16} className="text-danger" />, skipped: <Minus size={16} className="text-muted" />,
};
const WORD: Record<StageStatus, string> = { pending: "Waiting", running: "Running", done: "Done", partial: "Partly done", failed: "Failed", skipped: "Not run" };

const active = (r: Run | null) => r?.status === "queued" || r?.status === "running";

export default function Progress() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState<Project | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState("");
  const [stopping, setStopping] = useState(false);
  const [round, setRound] = useState(0);          // a new round starts polling again

  useEffect(() => { api.getProject(id).then(setProject).catch((e) => setError(api.errorMessage(e))); }, [id]);

  // Every state on this page is read from the backend; nothing is simulated.
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let stale = false;
    const poll = async () => {
      try {
        const next = await api.getRun(id);
        if (stale) return;
        setRun(next); setError("");
        if (next.status === "completed") return navigate(`/projects/${id}`, { replace: true });
        if (!active(next)) return;
      } catch (e) {
        if (stale || api.isNotFound(e)) return;    // never analysed: the start button is shown
        setError(api.errorMessage(e));
      }
      timer = setTimeout(poll, 1000);
    };
    poll();
    return () => { stale = true; clearTimeout(timer); };
  }, [id, navigate, round]);

  async function start() {
    setError(""); setStopping(false);
    try { setRun(await api.startAnalysis(id)); setRound((r) => r + 1); } catch (e) { setError(api.errorMessage(e)); }
  }
  async function stop() {
    setStopping(true);
    try { await api.cancelAnalysis(id); } catch (e) { setError(api.errorMessage(e)); setStopping(false); }
  }

  const before: Stage[] = [{ key: "upload", label: "Upload", status: "done", detail: project?.original_filename ?? "" }, { key: "extract", label: "Safe extraction", status: "done", detail: "" }];
  return (
    <>
      <TopBar />
      <main className="mx-auto max-w-3xl space-y-5 px-4 py-10">
        <div>
          <h1 className="text-xl font-semibold">{project?.name ?? "Project"}</h1>
          <p className="mt-1 text-sm text-muted" role="status">
            {!run ? "This project has not been analysed yet." : run.status === "queued" ? "Waiting for another analysis to finish."
              : run.status === "running" ? "Analysing. On a computer without a graphics card this can take many minutes. You can close this page and come back."
              : run.status === "partial" ? "The analysis finished, but some parts are missing." : run.status === "cancelled" ? "The analysis was stopped." : run.status === "failed" ? "The analysis failed." : "Finished."}
          </p>
        </div>
        {error && <ErrorNote>{error}</ErrorNote>}
        {run?.status === "failed" && run.error && <ErrorNote>{run.error}</ErrorNote>}
        {project && (
          <Panel>
            <ol className="space-y-3.5">
              {[...before, ...(run?.stages ?? [])].map((s) => (
                <li key={s.key} className="flex gap-3 text-sm">
                  <span className="mt-0.5 shrink-0" aria-hidden>{ICON[s.status]}</span>
                  <div className="min-w-0">
                    <p className={s.status === "pending" || s.status === "skipped" ? "text-muted" : "font-medium"}>{s.label}<span className="sr-only">: {WORD[s.status]}</span></p>
                    {s.detail && <p className="break-words text-muted">{s.detail}</p>}
                  </div>
                </li>
              ))}
            </ol>
          </Panel>
        )}
        <div className="flex flex-wrap gap-2">
          {run?.status === "partial" && <Link to={`/projects/${id}`} className="rounded-md bg-accent px-3.5 py-2 text-sm font-medium text-white hover:bg-accent-hover">View results</Link>}
          {active(run) ? <SecondaryButton onClick={stop} disabled={stopping}>{stopping ? "Stopping after the current step…" : "Stop analysis"}</SecondaryButton>
            : project && (run?.status === "partial" ? <SecondaryButton onClick={start}>Analyse again</SecondaryButton> : <Button onClick={start}>{run ? "Analyse again" : "Start analysis"}</Button>)}
          <Link to="/" className={secondaryClass}>All projects</Link>
        </div>
      </main>
    </>
  );
}
