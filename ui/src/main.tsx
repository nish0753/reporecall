import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import type { CloudConfig } from "./cloud/CloudApp";
import { localSource } from "./data/local";
import { DataContext } from "./data/source";
import "./index.css";

// Loaded only in cloud mode, so the local viewer never downloads supabase-js.
const CloudApp = lazy(() => import("./cloud/CloudApp").then((m) => ({ default: m.CloudApp })));

// Cloud mode when the build has Supabase settings (Phase 4); otherwise the local viewer API.
const env = import.meta.env;
const cloud: CloudConfig | null =
  env.VITE_SUPABASE_URL && env.VITE_SUPABASE_ANON_KEY
    ? {
        supabaseUrl: env.VITE_SUPABASE_URL,
        supabaseAnonKey: env.VITE_SUPABASE_ANON_KEY,
        mcpUrl: env.VITE_REPORECALL_MCP_URL || `${window.location.origin}/mcp`,
      }
    : null;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {cloud ? (
      <Suspense fallback={null}>
        <CloudApp config={cloud} />
      </Suspense>
    ) : (
      <DataContext.Provider value={localSource}>
        <App />
      </DataContext.Provider>
    )}
  </StrictMode>,
);
