export type RunStatus = "queued" | "running" | "completed" | "partial" | "failed" | "cancelled";
export type StageStatus = "pending" | "running" | "done" | "partial" | "failed" | "skipped";
export type Severity = "Critical" | "High" | "Medium" | "Low" | "Informational";
export type Source = "rule" | "model";

export interface Health {
  model: string;
  model_ready: boolean;
  model_problem: string | null;
  limits: { upload_mb: number; extracted_mb: number; file_mb: number; files: number };
}

export interface Project { id: string; name: string; original_filename: string; uploaded_at: string; analysis_status: RunStatus | null }
export interface Stage { key: string; label: string; status: StageStatus; detail: string }
export interface Run {
  id: string; project_id: string; status: RunStatus; model: string; stages: Stage[]; error: string | null;
  started_at: string; completed_at: string | null;
}

export interface TreeEntry { path: string; name: string; type: "file" | "directory"; size: number; ignored: boolean }
export interface FileView { path: string; size: number; content: string | null; note: string | null }

export interface Skipped { path: string; reason: string }
export interface Technology { name: string; group: string; framework: boolean; evidence: string[] }
export interface ScannedFile { path: string; size: number; lines: number; language: string | null; kind: string; symbols: string[]; importance: number }
export interface Scan {
  file_count: number; folder_count: number; total_lines: number;
  languages: { name: string; files: number; lines: number }[];
  technologies: Technology[];
  entry_points: { path: string; reason: string }[];
  routes: { method: string; path: string; file: string; line: number }[];
  imports: { source: string; target: string; line: number }[];
  folders: { path: string; files: number; role: string | null }[];
  files: ScannedFile[];
  excluded: Skipped[];
}
export interface Architecture {
  written_by_model: boolean; overview: string; description: string;
  components: { name: string; responsibility: string; files: string[] }[];
  folders: { path: string; explanation: string }[];
  flow: string[]; unknowns: string[];
  links: { source: string; target: string; kind: "imports" | "http" | "database"; count: number; example: string }[];
  diagram: string | null; diagram_note: string;
}
export interface Result {
  scan: Scan;
  architecture: Architecture;
  coverage: {
    rule_checked: string[];
    model_reviewed: { path: string; lines: number; reviewed_lines: number }[];
    not_reviewed: Skipped[];
    discarded_findings: number;
  };
  limitations: string[];
  source_unchanged: boolean;
}

export interface Finding {
  id: string; title: string; severity: Severity; category: string; kind: string; file: string;
  line_start: number | null; line_end: number | null; description: string; why_it_matters: string; evidence: string;
  confidence: "High" | "Medium" | "Low"; next_step: string; source: Source;
}
export interface Recommendation {
  id: string; title: string; priority: "Critical" | "High" | "Medium" | "Low"; related: string[]; current_situation: string;
  improvement: string; reason: string; steps: string[]; complexity: "Easy" | "Medium" | "Hard"; source: Source;
}
export interface Suggestion {
  finding_id: string; file: string; problem: string; original_code: string; original_start: number | null; language: string;
  suggested_code: string; explanation: string; why_better: string; imports: string[]; assumptions: string[];
  complete: boolean; warnings: string[]; model: string;
}

export interface Session { required: boolean; signed_in: boolean }
export interface ChatSource { path: string; line: number | null }
export interface ChatMessage {
  role: "user" | "assistant"; text: string; kind: "files" | "model"; sources: ChatSource[]; folders: string[]; note: string; created_at: string;
}
