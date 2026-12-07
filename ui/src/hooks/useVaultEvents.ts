import { useEffect, useRef, useState } from "react";
import type { VaultEvent } from "../api";

export type LiveStatus = "connecting" | "live" | "offline";

/** Subscribe to /api/events (watchdog → SSE). EventSource reconnects on its own. */
export function useVaultEvents(onEvent: (event: VaultEvent) => void): LiveStatus {
  const [status, setStatus] = useState<LiveStatus>("connecting");
  const handler = useRef(onEvent);
  handler.current = onEvent;

  useEffect(() => {
    const source = new EventSource("/api/events");
    source.onopen = () => setStatus("live");
    source.onerror = () =>
      setStatus(source.readyState === EventSource.CLOSED ? "offline" : "connecting");
    source.onmessage = (msg) => {
      try {
        const event = JSON.parse(msg.data) as VaultEvent;
        if (event.event === "ready") setStatus("live");
        else handler.current(event);
      } catch {
        /* ignore malformed frames */
      }
    };
    return () => source.close();
  }, []);

  return status;
}
