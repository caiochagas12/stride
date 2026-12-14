import { useEffect, useRef, useState } from "react";
import { Copy } from "lucide-react";
import { MorphButton } from "./MorphButton";
import { formatSession } from "../../lib/training/export";
import type { Routine, Session } from "../../lib/training/types";

export function CopySessionButton({ session, routine, compact = false }: { session: Session; routine?: Routine; compact?: boolean }) {
  const [status, setStatus] = useState<"idle" | "copying" | "copied" | "error">("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  async function copy() {
    if (timer.current) clearTimeout(timer.current);
    setStatus("copying");
    try {
      await navigator.clipboard.writeText(formatSession(session, routine));
      setStatus("copied");
      timer.current = setTimeout(() => setStatus("idle"), 2500);
    } catch {
      setStatus("error");
    }
  }
  return <div className={`tl-copy-session${compact ? " tl-copy-session-compact" : ""}`}>
    <MorphButton type="button" icon={Copy} confirmed={status === "copied"} title={status === "copied" ? "Copied!" : "Copy workout"} onClick={copy} disabled={status === "copying"}
      aria-label={`Copy session: ${session.routine}, ${session.date}`}>
      {status === "copied" ? "Copied!" : status === "copying" ? "Copying…" : "Copy workout"}
    </MorphButton>
    <span className="tl-copy-feedback" role="status">
      {status === "error" ? "Copy failed. Allow clipboard access and try again." : status === "copied" ? "Session copied to clipboard." : ""}
    </span>
  </div>;
}
