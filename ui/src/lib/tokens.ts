// Personal MCP tokens (cloud mode). The browser makes the token, stores only its SHA-256 in
// `mcp_tokens` (the same hash src/reporecall/remote.py checks) and shows it once.

export const TOKEN_PREFIX = "rr_";

function base64url(bytes: Uint8Array): string {
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/** `rr_` + 32 random bytes, base64url (46 characters). */
type Bytes = Uint8Array<ArrayBuffer>;

export function generateToken(random: (a: Bytes) => Bytes = (a) => crypto.getRandomValues(a)): string {
  return TOKEN_PREFIX + base64url(random(new Uint8Array(32)));
}

export async function sha256Hex(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export type ClientId = "claude-code" | "claude-desktop" | "cursor" | "gemini";

export interface ClientConfig {
  id: ClientId;
  label: string;
  where: string; // where to paste or run it
  snippet: string;
}

const json = (value: unknown) => JSON.stringify(value, null, 2);

/** Ready-to-paste configs for clients that can send an Authorization header. */
export function clientConfigs(mcpUrl: string, token: string): ClientConfig[] {
  const bearer = `Bearer ${token}`;
  return [
    {
      id: "claude-code",
      label: "Claude Code",
      where: "Run in a terminal",
      snippet: `claude mcp add --transport http reporecall ${mcpUrl} --header "Authorization: ${bearer}"`,
    },
    {
      id: "claude-desktop",
      label: "Claude Desktop",
      where: "claude_desktop_config.json (needs Node for mcp-remote)",
      snippet: json({
        mcpServers: {
          reporecall: {
            command: "npx",
            args: ["-y", "mcp-remote", mcpUrl, "--header", "Authorization:${AUTH_HEADER}"],
            env: { AUTH_HEADER: bearer },
          },
        },
      }),
    },
    {
      id: "cursor",
      label: "Cursor",
      where: "~/.cursor/mcp.json",
      snippet: json({ mcpServers: { reporecall: { url: mcpUrl, headers: { Authorization: bearer } } } }),
    },
    {
      id: "gemini",
      label: "Gemini CLI",
      where: "~/.gemini/settings.json",
      snippet: json({ mcpServers: { reporecall: { httpUrl: mcpUrl, headers: { Authorization: bearer } } } }),
    },
  ];
}
