import { useMemo, useState } from "react";
import { ChevronDown, ChevronRight, File, FileCode, FileText, Folder } from "lucide-react";
import type { TreeEntry } from "../../types";

const CODE = /\.(py|tsx?|jsx?|java|go|rs|rb|php|cs|c|h|cpp|html|css|sh|sql|vue|svelte)$/i;
const TEXT = /\.(md|txt|json|ya?ml|toml|ini|cfg)$/i;
const icon = (e: TreeEntry) =>
  e.type === "directory" ? Folder : CODE.test(e.name) ? FileCode : TEXT.test(e.name) ? FileText : File;

export default function FileTree({ entries, selected, counts, onSelect }: { entries: TreeEntry[]; selected: string | null; counts: Map<string, number>; onSelect: (path: string) => void }) {
  const [open, setOpen] = useState<Set<string>>(() => {
    // Start with the top level open, and the folders leading to a file that was linked to.
    const start = new Set(entries.filter((e) => e.type === "directory" && !e.path.includes("/") && !e.ignored).map((e) => e.path));
    selected?.split("/").slice(0, -1).forEach((_, i, parts) => start.add(parts.slice(0, i + 1).join("/")));
    return start;
  });
  const children = useMemo(() => {
    const map = new Map<string, TreeEntry[]>();
    for (const e of entries) {
      const parent = e.path.includes("/") ? e.path.slice(0, e.path.lastIndexOf("/")) : "";
      map.set(parent, [...(map.get(parent) ?? []), e]);
    }
    for (const list of map.values()) list.sort((a, b) => (a.type === b.type ? a.name.localeCompare(b.name) : a.type === "directory" ? -1 : 1));
    return map;
  }, [entries]);

  const render = (parent: string, depth: number) => (children.get(parent) ?? []).map((e) => {
    const Icon = icon(e);
    const expanded = open.has(e.path);
    const click = () => {
      if (e.type === "file") return onSelect(e.path);
      setOpen((prev) => { const next = new Set(prev); if (!next.delete(e.path)) next.add(e.path); return next; });
    };
    return (
      <li key={e.path}>
        <button onClick={click} aria-expanded={e.type === "directory" ? expanded : undefined} title={e.path}
          style={{ paddingLeft: depth * 12 + 4 }}
          className={`flex w-full items-center gap-1.5 rounded py-1 pr-2 text-left text-sm ${selected === e.path ? "bg-black/[0.06] font-medium" : "hover:bg-black/[0.03]"}`}>
          {e.type === "directory" ? (expanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />) : <span className="w-[13px]" />}
          <Icon size={14} className="shrink-0 text-muted" aria-hidden />
          <span className={`truncate ${e.ignored ? "text-muted" : ""}`}>{e.name}</span>
          {e.ignored && <span className="ml-auto shrink-0 text-xs text-muted">not analysed</span>}
          {counts.has(e.path) && <span className="ml-auto shrink-0 text-xs text-warn" title="Findings">{counts.get(e.path)}</span>}
        </button>
        {expanded && <ul>{render(e.path, depth + 1)}</ul>}
      </li>
    );
  });

  return <ul aria-label="Project files">{render("", 0)}</ul>;
}
