import type { Finding, Project, Recommendation, Result, Run, Suggestion } from "../types";

export const project: Project = { id: "p1", name: "shop", original_filename: "shop.zip", uploaded_at: "2026-01-01T00:00:00Z", analysis_status: "completed" };
export const run: Run = {
  id: "r1", project_id: "p1", status: "completed", model: "test-model", error: null, started_at: "2026-01-01T00:00:00Z", completed_at: "2026-01-01T00:01:00Z",
  stages: [{ key: "scan", label: "Scanning project", status: "done", detail: "3 files" }, { key: "code", label: "Code analysis", status: "partial", detail: "Ollama stopped" }],
};
export const result: Result = {
  scan: { file_count: 3, folder_count: 1, total_lines: 30, languages: [{ name: "Python", files: 2, lines: 30 }],
    technologies: [{ name: "FastAPI", group: "Backend", framework: true, evidence: ["requirements.txt:1"] }],
    entry_points: [], routes: [], imports: [], folders: [], files: [], excluded: [] },
  architecture: { written_by_model: true, overview: "A small shop.", description: "", components: [], folders: [], flow: [], unknowns: [], links: [], diagram: null, diagram_note: "Not enough evidence." },
  coverage: { rule_checked: ["a.py"], model_reviewed: [], not_reviewed: [], discarded_findings: 0 },
  limitations: ["The project was not run."], source_unchanged: true,
};
const finding = (id: string, extra: Partial<Finding>): Finding => ({
  id, title: "SQL query built from variables", severity: "High", category: "Security", kind: "Security risk", file: "a.py", line_start: 4, line_end: 4,
  description: "The `query` is assembled from variables.", why_it_matters: "SQL injection.", evidence: "db.execute(q)", confidence: "High", next_step: "Use parameters.", source: "rule", ...extra,
});
export const findings = [finding("f1", {}), finding("f2", { title: "Slow loop", severity: "Low", category: "Performance", source: "model" })];
export const recommendations: Recommendation[] = [];
export const suggestion: Suggestion = {
  finding_id: "f1", file: "a.py", problem: "x", original_code: "db.execute(q)", original_start: 4, language: "py", suggested_code: "db.execute(q, (x,))",
  explanation: "Uses parameters.", why_better: "Safer.", imports: [], assumptions: [], complete: true, warnings: ["Check it first."], model: "test-model",
};
