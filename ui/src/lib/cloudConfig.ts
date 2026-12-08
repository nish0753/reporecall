// Cloud viewer settings: Supabase URL + publishable key (public, RLS-scoped) and the MCP endpoint.

export interface CloudConfigShape {
  supabaseUrl: string;
  supabasePublishableKey: string;
  mcpUrl: string;
}

/** Validate settings from the build env or /api/app-config; null means local mode. */
export function cloudConfigFrom(raw: unknown, origin: string): CloudConfigShape | null {
  if (!raw || typeof raw !== "object") return null;
  const r = raw as Record<string, unknown>;
  const str = (v: unknown) => (typeof v === "string" && v.trim() ? v.trim() : null);
  const url = str(r.supabaseUrl);
  const key = str(r.supabasePublishableKey);
  if (!url || !key || !/^https?:\/\//.test(url)) return null;
  return { supabaseUrl: url, supabasePublishableKey: key, mcpUrl: str(r.mcpUrl) ?? `${origin}/mcp` };
}
