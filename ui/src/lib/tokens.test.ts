import { describe, expect, it } from "vitest";
import { clientConfigs, generateToken, sha256Hex, TOKEN_PREFIX } from "./tokens";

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
