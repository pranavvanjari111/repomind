import { useCallback, useEffect, useState } from "react";
import { Link, NavLink, Navigate, Outlet, useOutletContext, useParams } from "react-router-dom";
import { Boxes, FileText, FolderTree, Layers, LayoutDashboard, ListChecks, MessageSquare, Search, Wrench } from "lucide-react";
import Logo from "../common/Logo";
import { ErrorNote, Spinner } from "../common/ui";
import * as api from "../../services/api";
import type { Finding, Project, Recommendation, Result, Run, Suggestion } from "../../types";

export interface Analysis {
  project: Project; run: Run; result: Result; findings: Finding[]; recommendations: Recommendation[]; suggestions: Suggestion[];
  addSuggestion: (s: Suggestion) => void;
}
export const useAnalysis = () => useOutletContext<Analysis>();

const NAV = [
  { to: "", label: "Overview", icon: LayoutDashboard }, { to: "chat", label: "Ask questions", icon: MessageSquare },
  { to: "architecture", label: "Architecture", icon: Boxes },
  { to: "stack", label: "Technology stack", icon: Layers }, { to: "structure", label: "Project structure", icon: FolderTree },
  { to: "findings", label: "Code findings", icon: Search }, { to: "recommendations", label: "Recommendations", icon: ListChecks },
  { to: "suggestions", label: "Code suggestions", icon: Wrench }, { to: "report", label: "Final report", icon: FileText },
];

export default function ProjectLayout() {
  const { id = "" } = useParams();
  const [data, setData] = useState<Omit<Analysis, "addSuggestion"> | null>(null);
  const [state, setState] = useState<"loading" | "missing" | "error">("loading");
  const [error, setError] = useState("");

  useEffect(() => {
    setData(null); setState("loading");
    let stale = false;
    Promise.all([api.getProject(id), api.getRun(id), api.getResult(id), api.getFindings(id), api.getRecommendations(id), api.getSuggestions(id)])
      .then(([project, run, result, findings, recommendations, suggestions]) => {
        if (stale) return;
        document.title = `${project.name} · RepoMind`;
        setData({ project, run, result, findings, recommendations, suggestions });
      })
      .catch((e) => { if (!stale) { setState(api.isNotFound(e) ? "missing" : "error"); setError(api.errorMessage(e)); } });
    return () => { stale = true; document.title = "RepoMind"; };
  }, [id]);

  const addSuggestion = useCallback((s: Suggestion) =>
    setData((d) => d && { ...d, suggestions: [...d.suggestions.filter((x) => x.finding_id !== s.finding_id), s] }), []);

  if (state === "missing") return <Navigate to={`/projects/${id}/progress`} replace />;   // no results yet: show what is happening
  const link = ({ isActive }: { isActive: boolean }) =>
    `flex shrink-0 items-center gap-2.5 whitespace-nowrap rounded-md px-3 py-2 text-sm ${isActive ? "bg-black/[0.05] font-medium text-ink" : "text-muted hover:bg-black/[0.03] hover:text-ink"}`;
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded-md focus:border focus:border-line focus:bg-white focus:px-3 focus:py-2 focus:text-sm">Skip to content</a>
      <aside className="shrink-0 border-b border-line bg-white md:sticky md:top-0 md:h-screen md:w-56 md:overflow-y-auto md:border-b-0 md:border-r">
        <div className="flex items-center justify-between px-4 py-4 md:block">
          <Link to="/" aria-label="RepoMind home"><Logo /></Link>
          <div className="min-w-0 pl-4 text-right md:mt-5 md:pl-0 md:text-left">
            <p className="truncate text-sm font-medium" title={data?.project.name}>{data?.project.name}</p>
            <Link to="/" className="text-xs text-muted hover:text-ink">All projects</Link>
          </div>
        </div>
        <nav aria-label="Analysis" className="flex gap-0.5 overflow-x-auto px-2 pb-2 md:flex-col">
          {NAV.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} end={to === ""} className={link}><Icon size={16} aria-hidden /> {label}</NavLink>)}
        </nav>
      </aside>
      <main id="main" tabIndex={-1} className="mx-auto w-full min-w-0 max-w-6xl flex-1 space-y-5 px-4 py-6 md:px-8 md:py-8">
        {state === "error" ? <ErrorNote>{error}</ErrorNote> : data ? <Outlet context={{ ...data, addSuggestion } satisfies Analysis} /> : <Spinner />}
      </main>
    </div>
  );
}
