// The one interface components use for vault data. `local.ts` talks to the FastAPI viewer
// (`reporecall ui`); `cloud.ts` reads InsForge directly through RLS.

import { createContext, useContext } from "react";
import type { CodeSnippet, Doc, McpLaunch, Space, Tree, VaultEvent } from "../api";

export type LiveStatus = "connecting" | "live" | "offline";

export interface DataSource {
  readonly mode: "local" | "cloud";
  /** Code pills can show inline source (local clone). Cloud pills link to GitHub only. */
  readonly codeSnippets: boolean;
  fetchTree(): Promise<Tree>;
  fetchDoc(space: Space, folder: string, path: string): Promise<Doc>;
  fetchCode(repo: string, path: string, start: number, end: number): Promise<CodeSnippet>;
  /** A URL for a binary vault file (diagram, PDF). Cloud URLs are short-lived signed URLs. */
  assetUrl(space: Space, folder: string, path: string, download?: boolean): Promise<string>;
  /**
   * Save a vault file to disk. Never renders it on the viewer's origin: local files come as
   * `attachment`, cloud text documents as a Blob, cloud bucket files via their signed CDN URL.
   */
  download(space: Space, folder: string, path: string): Promise<void>;
  /** Local mode: how an AI client launches this machine's MCP server. Cloud: null. */
  localLaunch(): Promise<McpLaunch | null>;
  /**
   * Live changes. Events without `filename` mean "something changed; reload the tree".
   * Returns an unsubscribe function.
   */
  subscribe(onEvent: (event: VaultEvent) => void, onStatus: (status: LiveStatus) => void): () => void;
}

export const DataContext = createContext<DataSource | null>(null);

export function useData(): DataSource {
  const source = useContext(DataContext);
  if (!source) throw new Error("DataContext missing");
  return source;
}
