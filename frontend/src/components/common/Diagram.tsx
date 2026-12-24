import { useEffect, useId, useState } from "react";
import { Code, Muted, Spinner } from "./ui";

/** Renders Mermaid source. The library is only downloaded when a diagram is shown. */
export default function Diagram({ source }: { source: string }) {
  const id = `d${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const [svg, setSvg] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let stale = false;
    import("mermaid").then(async ({ default: mermaid }) => {
      mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "neutral", fontFamily: "IBM Plex Sans, sans-serif", flowchart: { useMaxWidth: true } });
      const out = await mermaid.render(id, source);
      if (!stale) setSvg(out.svg);
    }).catch(() => { if (!stale) setFailed(true); });
    return () => { stale = true; };
  }, [id, source]);
  if (failed) return <div className="space-y-2"><Muted>The diagram could not be drawn. This is its source:</Muted><Code code={source} copy /></div>;
  if (!svg) return <Spinner />;
  // Safe: Mermaid's strict mode sanitises labels, and the source holds only folder names built by the backend.
  return <div role="img" aria-label="Module diagram. The table of module relationships lists the same links." className="flex justify-center overflow-x-auto [&_svg]:h-auto" dangerouslySetInnerHTML={{ __html: svg }} />;
}
