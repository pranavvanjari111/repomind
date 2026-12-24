import { useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { ArrowUp, Square } from "lucide-react";
import Answer from "../components/Answer";
import FileLink from "../components/FileLink";
import { ErrorNote, Muted, PageTitle, SecondaryButton, Spinner } from "../components/common/ui";
import { useAnalysis } from "../components/layout/ProjectLayout";
import * as api from "../services/api";
import type { ChatMessage } from "../types";

export default function Chat() {
  const { project, result: { scan } } = useAnalysis();
  const files = useMemo(() => new Set(scan.files.map((f) => f.path)), [scan]);
  const [messages, setMessages] = useState<ChatMessage[] | null>(null);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<{ question: string; text: string } | null>(null);
  const [error, setError] = useState("");
  const abort = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const follow = useRef(true);                 // scroll along, unless the reader has scrolled up

  useEffect(() => {
    api.getChat(project.id).then(setMessages).catch((e) => { setMessages([]); setError(api.errorMessage(e)); });
    return () => abort.current?.abort();
  }, [project.id]);
  useEffect(() => {
    const onScroll = () => { follow.current = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 160; };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  useEffect(() => { if (follow.current && (pending || messages?.length)) end.current?.scrollIntoView?.({ block: "end" }); }, [messages, pending]);

  async function ask(question: string) {
    question = question.trim();
    if (!question || pending) return;
    const controller = (abort.current = new AbortController());
    let text = "";
    follow.current = true;
    setDraft(""); setError(""); setPending({ question, text });
    const asked: ChatMessage = { role: "user", text: question, kind: "model", sources: [], folders: [], note: "", created_at: "" };
    try {
      const reply = await api.askChat(project.id, question, (t) => { text = t; setPending({ question, text }); }, controller.signal);
      setMessages((m) => [...(m ?? []), asked, reply]);
    } catch (e) {
      if (controller.signal.aborted) {
        if (text) setMessages((m) => [...(m ?? []), asked, { ...asked, role: "assistant", text, note: "This answer was stopped before it was complete." }]);
        else setDraft(question);
      } else { setError(e instanceof Error ? e.message : "Something went wrong. Try again."); setDraft(question); }
    }
    setPending(null);
  }

  const submit = (e: FormEvent) => { e.preventDefault(); ask(draft); };
  const keys = (e: KeyboardEvent) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); ask(draft); } };

  async function clear() {
    if (!window.confirm("Delete all questions and answers for this project? This cannot be undone.")) return;
    try { await api.clearChat(project.id); setMessages([]); setError(""); } catch (e) { setError(api.errorMessage(e)); }
  }

  const top = scan.files.filter((f) => f.importance).sort((a, b) => b.importance - a.importance);
  const name = top[0]?.path.split("/").pop(), folder = scan.folders.find((f) => f.role && f.files > 0)?.path;
  const ideas = ["Show the folder structure", name && `Show the code of ${name}`, folder && `What is inside the ${folder} folder?`, "How does this project work?"].filter((x): x is string => Boolean(x));

  return (
    <div className="flex min-h-[calc(100vh-9rem)] flex-col gap-5 md:min-h-[calc(100vh-4rem)]">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle title="Ask questions">Ask where something is, what a folder contains, to see code, or how a part works.</PageTitle>
        {!!messages?.length && !pending && <SecondaryButton onClick={clear}>Clear chat</SecondaryButton>}
      </div>
      <div className="flex-1 space-y-5" aria-live="polite" aria-busy={!!pending}>
        {!messages && <Spinner />}
        {messages?.length === 0 && !pending && (
          <ul className="flex flex-wrap gap-2">{ideas.map((q) => <li key={q}><SecondaryButton onClick={() => ask(q)}>{q}</SecondaryButton></li>)}</ul>
        )}
        {messages?.map((m, i) => (m.role === "user" ? <Asked key={i} text={m.text} /> : <Reply key={i} message={m} files={files} />))}
        {pending && <><Asked text={pending.question} />{pending.text ? <div className="rounded-md border border-line bg-white p-4"><Answer text={pending.text} files={files} /></div> : <Thinking />}</>}
        {error && <ErrorNote>{error}</ErrorNote>}
      </div>
      <form onSubmit={submit} className="sticky bottom-0 -mx-1 bg-canvas px-1 pb-3 pt-1">
        <div className="flex items-end gap-2 rounded-md border border-line bg-white p-2 focus-within:border-accent">
          <textarea aria-label="Your question" rows={Math.min(6, draft.split("\n").length)} maxLength={2000} value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={keys}
            placeholder={name ? `Where is ${name}?` : "Ask about this project"} className="min-w-0 flex-1 resize-none bg-transparent px-2 py-1.5 text-sm outline-none" />
          {pending
            ? <button type="button" onClick={() => abort.current?.abort()} aria-label="Stop" className="rounded-md bg-ink p-2 text-white"><Square size={16} /></button>
            : <button type="submit" disabled={!draft.trim()} aria-label="Ask" className="rounded-md bg-accent p-2 text-white hover:bg-accent-hover disabled:opacity-50"><ArrowUp size={16} /></button>}
        </div>
      </form>
      <div ref={end} />
    </div>
  );
}

const Asked = ({ text }: { text: string }) => <div className="ml-auto w-fit max-w-[85%] whitespace-pre-wrap break-words rounded-md bg-accent/10 px-3.5 py-2 text-sm">{text}</div>;

function Thinking() {
  const [slow, setSlow] = useState(false);
  useEffect(() => { const t = setTimeout(() => setSlow(true), 1500); return () => clearTimeout(t); }, []);
  return <div className="flex items-center gap-2"><Spinner />{slow && <Muted>The model is reading the relevant files. This can take a minute or more.</Muted>}</div>;
}

function Reply({ message: m, files }: { message: ChatMessage; files: Set<string> }) {
  return (
    <div className="space-y-3 rounded-md border border-line bg-white p-4">
      <Answer text={m.text} files={files} />
      {m.note && <p className="text-xs text-warn">{m.note}</p>}
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 border-t border-line pt-3 text-xs text-muted">
        {m.kind === "files" ? <span>Read directly from your files</span> : <span>Written by the AI model, so check it against the code.{m.sources.length > 0 && " It was shown:"}</span>}
        {m.kind === "model" && m.sources.map((s) => <FileLink key={s.path} path={s.path} line={s.line} />)}
      </div>
    </div>
  );
}
