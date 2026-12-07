// MCP client configs.
// Cloud mode: chatbots connect with OAuth (just the server URL; they sign in on /login).
// Header-based clients can use a personal token instead: the browser makes it, stores only
// its SHA-256 in `mcp_tokens` (the same hash src/reporecall/oauth.py checks) and shows it once.
// Local mode: stdio launch settings from GET /api/connect.

import type { McpLaunch } from "../api";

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

export interface ChatbotGuide {
  id: string;
  label: string;
  steps: string[];
}

/** Clients that connect with OAuth: give them the URL; they open RepoRecall's sign-in page. */
export function chatbotGuides(mcpUrl: string): ChatbotGuide[] {
  return [
    {
      id: "claude",
      label: "Claude (claude.ai / Desktop)",
      steps: [
        "Settings → Connectors → Add custom connector.",
        `Name it RepoRecall and paste ${mcpUrl}`,
        "Click Connect and sign in with your RepoRecall account.",
      ],
    },
    {
      id: "chatgpt",
      label: "ChatGPT",
      steps: [
        "Settings → Apps & Connectors → Advanced → turn on Developer mode (paid plans).",
        `Create a connector with the URL ${mcpUrl} and OAuth authentication.`,
        "Sign in with your RepoRecall account when ChatGPT opens the login page.",
      ],
    },
    {
      id: "claude-code",
      label: "Claude Code",
      steps: [
        `Run: claude mcp add --transport http reporecall ${mcpUrl}`,
        "In Claude Code, run /mcp, pick reporecall and choose Authenticate.",
      ],
    },
    {
      id: "gemini",
      label: "Gemini CLI",
      steps: [
        `Add to ~/.gemini/settings.json: "mcpServers": { "reporecall": { "httpUrl": "${mcpUrl}" } }`,
        "Run /mcp auth reporecall and sign in.",
      ],
    },
  ];
}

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

/** POSIX shell quoting for a copy-pasted command line. */
export function shellQuote(value: string): string {
  return /^[A-Za-z0-9_\-./:=@,+]+$/.test(value) ? value : `'${value.replace(/'/g, "'\\''")}'`;
}

/** Configs that launch the local stdio server (no token: it runs as you, on your machine). */
export function localClientConfigs(launch: McpLaunch): ClientConfig[] {
  const server = { command: launch.command, args: launch.args, env: launch.env };
  const envFlags = Object.entries(launch.env).map(([k, v]) => `-e ${shellQuote(`${k}=${v}`)}`);
  return [
    {
      id: "claude-code",
      label: "Claude Code",
      where: "Run in a terminal",
      snippet: [
        "claude mcp add reporecall",
        ...envFlags,
        ["--", launch.command, ...launch.args].map((a, i) => (i ? shellQuote(a) : a)).join(" "),
      ].join(" \\\n  "),
    },
    {
      id: "claude-desktop",
      label: "Claude Desktop",
      where: "~/Library/Application Support/Claude/claude_desktop_config.json, then restart Claude",
      snippet: json({ mcpServers: { reporecall: server } }),
    },
    { id: "cursor", label: "Cursor", where: "~/.cursor/mcp.json", snippet: json({ mcpServers: { reporecall: server } }) },
    {
      id: "gemini",
      label: "Gemini CLI",
      where: "~/.gemini/settings.json",
      snippet: json({ mcpServers: { reporecall: server } }),
    },
  ];
}
