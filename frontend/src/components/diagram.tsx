"use client";
import { useEffect, useId, useState } from "react";
import { useTheme } from "./theme";

/** Generated diagrams are untrusted, so Mermaid runs in strict mode: no scripts, links or HTML labels. */
export function Diagram({ title, source }: { title: string; source: string }) {
  const id = `m${useId().replace(/\W/g, "")}`;
  const theme = useTheme();
  const [svg, setSvg] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let current = true;
    void (async () => {
      try {
        const mermaid = (await import("mermaid")).default;
        mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: theme === "light" ? "neutral" : "dark", fontFamily: "system-ui, sans-serif" });
        const result = await mermaid.render(id, source);
        if (current) { setSvg(result.svg); setFailed(false); }
      } catch {
        if (current) setFailed(true);
      }
    })();
    return () => { current = false; };
  }, [id, source, theme]);
  return (
    <figure className="grid gap-3">
      {failed ? <p className="text-warn">This diagram could not be drawn. Its source is below.</p>
        : <div tabIndex={0} className="mermaid-box min-h-24 overflow-x-auto rounded-lg border border-line bg-page p-4" role="img" aria-label={title} dangerouslySetInnerHTML={{ __html: svg }} />}
      <details open={failed}><summary className="cursor-pointer text-[13px] text-ink-2">Diagram source</summary><pre className="code mt-2">{source}</pre></details>
    </figure>
  );
}
