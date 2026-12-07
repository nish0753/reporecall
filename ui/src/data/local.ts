// Local mode: the read-only FastAPI viewer API (src/reporecall/web_server.py) and its SSE stream.

import { ApiError, type CodeSnippet, type Doc, type McpLaunch, type Space, type Tree, type VaultEvent } from "../api";
import { baseName, saveHref } from "../lib/download";
import { assetUrl } from "../lib/vault";
import type { DataSource, LiveStatus } from "./source";

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url, { headers: { Accept: "application/json" } });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const localSource: DataSource = {
  mode: "local",
  codeSnippets: true,

  fetchTree: () => getJson<Tree>("/api/vault/tree"),

  fetchDoc(space: Space, folder: string, path: string) {
    const q = new URLSearchParams({ space, folder, path, parse: "true" });
    return getJson<Doc>(`/api/vault/file?${q}`);
  },

  fetchCode(repo: string, path: string, start: number, end: number) {
    const q = new URLSearchParams({ repo, path, start: String(start), end: String(end) });
    return getJson<CodeSnippet>(`/api/vault/code?${q}`);
  },

  localLaunch: () => getJson<McpLaunch>("/api/connect"),

  assetUrl: (space, folder, path, download = false) =>
    Promise.resolve(assetUrl(space, folder, path, download)),

  download(space, folder, path) {
    // The server always answers ?download=true with Content-Disposition: attachment.
    saveHref(assetUrl(space, folder, path, true), baseName(path));
    return Promise.resolve();
  },

  subscribe(onEvent: (event: VaultEvent) => void, onStatus: (status: LiveStatus) => void) {
    // watchdog → SSE. EventSource reconnects on its own.
    const source = new EventSource("/api/events");
    source.onopen = () => onStatus("live");
    source.onerror = () => onStatus(source.readyState === EventSource.CLOSED ? "offline" : "connecting");
    source.onmessage = (msg) => {
      try {
        const event = JSON.parse(msg.data) as VaultEvent;
        if (event.event === "ready") onStatus("live");
        else onEvent(event);
      } catch {
        /* ignore malformed frames */
      }
    };
    return () => source.close();
  },
};
