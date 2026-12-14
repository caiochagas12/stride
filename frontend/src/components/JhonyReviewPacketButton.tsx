import { Copy } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { apiRequest } from "../lib/training/api";
import { MorphButton } from "./training/MorphButton";

interface JhonyReviewPacket {
  text: string;
}

export function JhonyReviewPacketButton() {
  const [status, setStatus] = useState<"idle" | "copying" | "copied" | "error">("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  async function copyPacket() {
    if (timer.current) clearTimeout(timer.current);
    setStatus("copying");
    try {
      const packet = await apiRequest<JhonyReviewPacket>("/api/jhony-review");
      await navigator.clipboard.writeText(packet.text);
      setStatus("copied");
      timer.current = setTimeout(() => setStatus("idle"), 3000);
    } catch {
      setStatus("error");
    }
  }

  return <div className="tl-copy-session">
    <MorphButton type="button" icon={Copy} confirmed={status === "copied"} title="Copy weekly review" onClick={copyPacket} disabled={status === "copying"}
      aria-label="Copy weekly review data">
      {status === "copied" ? "Copied!" : status === "copying" ? "Preparing…" : "Copy weekly review"}
    </MorphButton>
    <span className="tl-copy-feedback" role="status">
      {status === "error" ? "Could not prepare the review. Try again." : status === "copied" ? "Week copied. Paste it into JHONY." : ""}
    </span>
  </div>;
}
