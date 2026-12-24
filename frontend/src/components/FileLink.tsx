import { Link, useParams } from "react-router-dom";

/** A path that opens in the project structure page, at a line if there is one. */
export default function FileLink({ path, line }: { path: string; line?: number | null }) {
  const { id } = useParams();
  const query = new URLSearchParams({ file: path, ...(line ? { line: String(line) } : {}) });
  return <Link to={`/projects/${id}/structure?${query}`} className="break-all font-mono text-xs text-accent hover:underline">{path}{line ? `:${line}` : ""}</Link>;
}
