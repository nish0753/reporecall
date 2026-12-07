// Cloud viewer settings: InsForge URL + anon key (public, RLS-scoped) and the MCP endpoint.

export interface CloudConfigShape {
  insforgeUrl: string;
  insforgeAnonKey: string;
  mcpUrl: string;
}

/** Validate settings from the build env or /api/app-config; null means local mode. */
export function cloudConfigFrom(raw: unknown, origin: string): CloudConfigShape | null {
  if (!raw || typeof raw !== "object") return null;
  const r = raw as Record<string, unknown>;
  const str = (v: unknown) => (typeof v === "string" && v.trim() ? v.trim() : null);
  const url = str(r.insforgeUrl);
  const key = str(r.insforgeAnonKey);
  if (!url || !key || !/^https?:\/\//.test(url)) return null;
  return { insforgeUrl: url, insforgeAnonKey: key, mcpUrl: str(r.mcpUrl) ?? `${origin}/mcp` };
}
