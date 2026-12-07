import { describe, expect, it } from "vitest";
import { chatbotGuides, clientConfigs, generateToken, sha256Hex, TOKEN_PREFIX } from "./tokens";

describe("tokens", () => {
  it("generates rr_ tokens the server accepts (24-128 chars)", () => {
    const token = generateToken();
    expect(token.startsWith(TOKEN_PREFIX)).toBe(true);
    expect(token).toHaveLength(46);
    expect(token).toMatch(/^rr_[A-Za-z0-9_-]+$/);
    expect(generateToken()).not.toBe(token);
    expect(generateToken((a) => a.fill(255))).toBe("rr_" + "_".repeat(42) + "8");
  });

  it("hashes exactly like remote.hash_token (Python hashlib.sha256)", async () => {
    expect(await sha256Hex("rr_test-token-0123456789abcdef")).toBe(
      "903aa17d7ef2489b5fdf2104007f27a8bd2b9362e95fa43e85db9a21890c5fa4",
    );
  });

  it("builds a config for each header-capable client", () => {
    const configs = clientConfigs("https://mcp.example/mcp", "rr_abc");
    expect(configs.map((c) => c.id)).toEqual(["claude-code", "claude-desktop", "cursor", "gemini"]);
    for (const c of configs) expect(c.snippet).toContain("https://mcp.example/mcp");
    expect(configs[0].snippet).toBe(
      'claude mcp add --transport http reporecall https://mcp.example/mcp --header "Authorization: Bearer rr_abc"',
    );
    expect(JSON.parse(configs[2].snippet).mcpServers.reporecall.headers.Authorization).toBe("Bearer rr_abc");
    expect(JSON.parse(configs[1].snippet).mcpServers.reporecall.env.AUTH_HEADER).toBe("Bearer rr_abc");
  });
});

describe("chatbot guides", () => {
  it("gives every OAuth client the server URL and no token", () => {
    const guides = chatbotGuides("https://rr.example/mcp");
    expect(guides.map((g) => g.id)).toEqual(["claude", "chatgpt", "claude-code", "gemini"]);
    for (const g of guides) {
      expect(g.steps.join(" ")).toContain("https://rr.example/mcp");
      expect(g.steps.join(" ")).not.toContain(TOKEN_PREFIX);
    }
  });
});

describe("local client configs", () => {
  const launch = {
    command: "/Users/me/My Projects/RepoRecall/.venv/bin/python",
    args: ["-m", "reporecall.cli", "mcp"],
    env: { PYTHONPATH: "/Users/me/My Projects/RepoRecall/src", REPORECALL_VAULT_DIR: "/Users/me/.repo-vault" },
    mmdc_found: true,
  };

  it("quotes paths with spaces in the Claude Code command", async () => {
    const { localClientConfigs, shellQuote } = await import("./tokens");
    expect(shellQuote("a b")).toBe("'a b'");
    expect(shellQuote("it's")).toBe("'it'\\''s'");
    expect(shellQuote("/plain/path")).toBe("/plain/path");
    const cmd = localClientConfigs(launch)[0].snippet;
    expect(cmd).toContain("claude mcp add reporecall");
    expect(cmd).toContain("-e 'PYTHONPATH=/Users/me/My Projects/RepoRecall/src'");
    expect(cmd).toContain("-- '/Users/me/My Projects/RepoRecall/.venv/bin/python' -m reporecall.cli mcp");
  });

  it("uses the stdio command/args/env shape for JSON clients", async () => {
    const { localClientConfigs } = await import("./tokens");
    for (const c of localClientConfigs(launch).slice(1)) {
      const server = JSON.parse(c.snippet).mcpServers.reporecall;
      expect(server).toEqual({ command: launch.command, args: launch.args, env: launch.env });
    }
  });
});
