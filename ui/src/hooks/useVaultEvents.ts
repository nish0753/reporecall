import { useEffect, useRef, useState } from "react";
import type { VaultEvent } from "../api";
import { useData, type LiveStatus } from "../data/source";

export type { LiveStatus };

/** Subscribe to live vault changes (local: watchdog → SSE; cloud: Supabase Realtime). */
export function useVaultEvents(onEvent: (event: VaultEvent) => void): LiveStatus {
  const data = useData();
  const [status, setStatus] = useState<LiveStatus>("connecting");
  const handler = useRef(onEvent);
  handler.current = onEvent;

  useEffect(() => data.subscribe((event) => handler.current(event), setStatus), [data]);

  return status;
}
