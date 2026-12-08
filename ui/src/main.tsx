import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import type { CloudConfig } from "./cloud/CloudApp";
import { localSource } from "./data/local";
import { DataContext } from "./data/source";
import { cloudConfigFrom } from "./lib/cloudConfig";
import { installSpotlight } from "./lib/spotlight";
import "./index.css";

// Loaded only in cloud mode, so the local viewer never downloads supabase-js.
const CloudApp = lazy(() => import("./cloud/CloudApp").then((m) => ({ default: m.CloudApp })));

/**
 * Cloud mode when the build has Supabase settings, or when the hosted server
 * (`reporecall serve`) hands them out at runtime from /api/app-config. The local viewer
 * answers that path with 404, so it falls through to the local API.
 */
async function loadCloudConfig(): Promise<CloudConfig | null> {
  const env = import.meta.env;
  const built = cloudConfigFrom({
    supabaseUrl: env.VITE_SUPABASE_URL,
    supabasePublishableKey: env.VITE_SUPABASE_PUBLISHABLE_KEY,
    mcpUrl: env.VITE_REPORECALL_MCP_URL,
  }, window.location.origin);
  if (built) return built;
  try {
    const res = await fetch("/api/app-config", { headers: { Accept: "application/json" } });
    if (!res.ok || !res.headers.get("content-type")?.includes("application/json")) return null;
    return cloudConfigFrom(await res.json(), window.location.origin);
  } catch {
    return null;
  }
}

installSpotlight();

void loadCloudConfig().then((cloud) => {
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
});
