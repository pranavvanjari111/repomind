import { memo, type ReactNode } from "react";
import Markdown, { type Components } from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";
import { CopyButton } from "./common/ui";
import FileLink from "./FileLink";

interface HastNode { type: string; value?: string; tagName?: string; children?: HastNode[]; properties?: Record<string, unknown> }

const textOf = (node: HastNode | undefined): string => (node ? node.value ?? (node.children ?? []).map(textOf).join("") : "");

const NAMES: Record<string, string> = { javascript: "JavaScript", typescript: "TypeScript", tsx: "TypeScript (TSX)", jsx: "JavaScript (JSX)", python: "Python", json: "JSON", css: "CSS", html: "HTML", bash: "Shell", yaml: "YAML", sql: "SQL", java: "Java", markdown: "Markdown" };

/** A code block with its language, highlighting and a copy button. */
function Block({ node, children }: { node?: unknown; children?: ReactNode }) {
  const code = (node as HastNode | undefined)?.children?.find((c) => c.tagName === "code");
  const language = ((code?.properties?.className as string[] | undefined) ?? []).find((c) => c.startsWith("language-"))?.slice(9) ?? "";
  return (
    <div className="my-3 overflow-hidden rounded-md border border-line">
      <div className="flex items-center justify-between border-b border-line bg-canvas px-3 py-1.5">
        <span className="text-xs text-muted">{NAMES[language] ?? (language === "text" || !language ? "Text" : language)}</span>
        <CopyButton text={textOf(code).replace(/\n$/, "")} label={language === "text" || !language ? "Copy" : "Copy code"} />
      </div>
      <pre tabIndex={0} aria-label="Code" className="max-h-[70vh] overflow-auto bg-white p-3 font-mono text-xs leading-5 [&_code]:bg-transparent [&_code]:p-0">{children}</pre>
    </div>
  );
}

interface Props { text: string; files: Set<string> }

/** Renders an answer's Markdown. HTML in it stays plain text, and links and images are never loaded or followed. */
export default memo(function Answer({ text, files }: Props) {
  const components: Components = {
    pre: Block,
    code({ className, children }) {
      if (className) return <code className={className}>{children}</code>;
      const value = String(children), [, path, line] = value.match(/^(?:\.\/)?(.+?)(?::(\d+))?$/) ?? [];
      if (path && files.has(path)) return <FileLink path={path} line={line ? Number(line) : null} />;
      return <code className="break-words rounded bg-black/[0.05] px-1 font-mono text-[0.9em]">{children}</code>;
    },
    a: ({ href, children }) => <span>{children}{href && !String(children).includes(href) && ` (${href})`}</span>,
    img: ({ alt }) => <span>{alt}</span>,
  };
  return (
    <div className="answer min-w-0 text-sm leading-6">
      <Markdown remarkPlugins={[remarkGfm]} rehypePlugins={[[rehypeHighlight, { detect: false, plainText: ["text", "tree"] }]]} components={components}>{text}</Markdown>
    </div>
  );
});
