import axios from "axios";
import type { ChatMessage, ChatSource, FileView, Finding, Health, Project, Recommendation, Result, Run, Session, Suggestion, TreeEntry } from "../types";

export const http = axios.create({ baseURL: "/api" });

/** Sent when the server no longer accepts the session, so the sign-in page can be shown. */
export const SIGNED_OUT = "repomind:signed-out";
http.interceptors.response.use(undefined, (err) => {
  if (axios.isAxiosError(err) && err.response?.status === 401 && err.config?.url !== "/session") window.dispatchEvent(new Event(SIGNED_OUT));
  return Promise.reject(err);
});

class WrongServer extends Error {}

/** Turn any API error into a readable message. */
export function errorMessage(err: unknown): string {
  if (err instanceof WrongServer) return NOT_THE_API;
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail;
    if (typeof detail === "string") return detail;
    // Vite's proxy answers 500 with an empty body when the backend is not running.
    if (!err.response || (err.response.status >= 500 && !detail)) return "Cannot reach the RepoMind backend. Check that it is running.";
  }
  return "Something went wrong. Try again.";
}

/** Shown when something answers, but not RepoMind's API: a wrong proxy, a separate web host or another local program. */
export const NOT_THE_API = "RepoMind's API was not found at this address. " + (import.meta.env.DEV
  ? "Check that the RepoMind backend is running on port 8000, and not another program."
  : "The server may be starting or set up incorrectly. Try again in a minute.");

export const isNotFound = (err: unknown) => axios.isAxiosError(err) && err.response?.status === 404;

const get = async <T>(url: string, params?: object) => (await http.get<T>(url, { params })).data;

export async function getSession(): Promise<Session> {
  const session = await get<Session>("/session").catch((err) => { throw isNotFound(err) ? new WrongServer() : err; });
  if (typeof session?.signed_in !== "boolean") throw new WrongServer();      // for example a web page instead of JSON
  return session;
}
export const signIn = async (password: string) => { await http.post("/session", { password }); };
export const signOut = async () => { await http.delete("/session"); window.dispatchEvent(new Event(SIGNED_OUT)); };
export const getHealth = () => get<Health>("/health");
export const listProjects = () => get<Project[]>("/projects");
export const getProject = (id: string) => get<Project>(`/projects/${id}`);
export const deleteProject = async (id: string) => { await http.delete(`/projects/${id}`); };
export const getTree = (id: string) => get<{ entries: TreeEntry[]; truncated: boolean }>(`/projects/${id}/tree`);
export const getFile = (id: string, path: string) => get<FileView>(`/projects/${id}/file`, { path });

export async function uploadProject(file: File, onProgress: (percent: number) => void): Promise<Project> {
  const body = new FormData();
  body.append("file", file);
  return (await http.post<Project>("/projects", body, {
    onUploadProgress: (e) => onProgress(e.total ? Math.round((e.loaded / e.total) * 100) : 0),
  })).data;
}

export const startAnalysis = async (id: string) => (await http.post<Run>(`/projects/${id}/analysis`)).data;
export const cancelAnalysis = async (id: string) => (await http.post<Run>(`/projects/${id}/analysis/cancel`)).data;
export const getRun = (id: string) => get<Run>(`/projects/${id}/analysis`);
export const getResult = (id: string) => get<Result>(`/projects/${id}/result`);
export const getFindings = (id: string) => get<Finding[]>(`/projects/${id}/findings`);
export const getRecommendations = (id: string) => get<Recommendation[]>(`/projects/${id}/recommendations`);
export const getSuggestions = (id: string) => get<Suggestion[]>(`/projects/${id}/suggestions`);
export const requestSuggestion = async (findingId: string, regenerate = false) =>
  (await http.post<Suggestion>(`/findings/${findingId}/suggestion`, null, { params: regenerate ? { regenerate } : {} })).data;
export const reportUrl = (id: string) => `/api/projects/${id}/report.md`;

export const getChat = (id: string) => get<ChatMessage[]>(`/projects/${id}/chat`);
export const clearChat = async (id: string) => { await http.delete(`/projects/${id}/chat`); };

type ChatEvent = { type: "start"; sources: ChatSource[] } | { type: "text"; text: string } | { type: "done"; message: ChatMessage } | { type: "error"; detail: string };

/** Ask a question. `onText` receives the answer so far while the model writes. Uses fetch because axios cannot stream. */
export async function askChat(id: string, question: string, onText: (text: string) => void, signal: AbortSignal): Promise<ChatMessage> {
  const res = await fetch(`/api/projects/${id}/chat`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question }), signal });
  if (!res.ok || !res.body) {
    if (res.status === 401) window.dispatchEvent(new Event(SIGNED_OUT));
    const detail = (await res.json().catch(() => null))?.detail;
    throw new Error(typeof detail === "string" ? detail : "Cannot reach the RepoMind backend. Check that it is running.");
  }
  const reader = res.body.getReader(), decoder = new TextDecoder();
  let buffer = "", text = "";
  for (;;) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";
    for (const line of lines.filter(Boolean)) {
      const event = JSON.parse(line) as ChatEvent;
      if (event.type === "text") onText((text += event.text));
      if (event.type === "done") return event.message;
      if (event.type === "error") throw new Error(event.detail);
    }
    if (done) throw new Error("The connection was lost before the answer was complete.");
  }
}
