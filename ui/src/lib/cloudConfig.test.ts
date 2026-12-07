import { describe, expect, it } from "vitest";
import { cloudConfigFrom } from "./cloudConfig";

describe("cloudConfigFrom", () => {
  const origin = "https://rr.example";

  it("accepts complete settings and defaults the MCP URL to this origin", () => {
    expect(cloudConfigFrom({ insforgeUrl: "https://x.insforge.app", insforgeAnonKey: "k" }, origin)).toEqual({
      insforgeUrl: "https://x.insforge.app",
      insforgeAnonKey: "k",
      mcpUrl: "https://rr.example/mcp",
    });
  });

  it("means local mode for missing or malformed settings", () => {
    for (const raw of [null, "x", {}, { insforgeUrl: "x.app", insforgeAnonKey: "k" }, { insforgeUrl: "https://x" }]) {
      expect(cloudConfigFrom(raw, origin)).toBeNull();
    }
  });
});
