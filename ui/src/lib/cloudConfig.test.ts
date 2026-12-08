import { describe, expect, it } from "vitest";
import { cloudConfigFrom } from "./cloudConfig";

describe("cloudConfigFrom", () => {
  const origin = "https://rr.example";

  it("accepts complete settings and defaults the MCP URL to this origin", () => {
    expect(cloudConfigFrom({ supabaseUrl: "https://x.supabase.co", supabasePublishableKey: "k" }, origin)).toEqual({
      supabaseUrl: "https://x.supabase.co",
      supabasePublishableKey: "k",
      mcpUrl: "https://rr.example/mcp",
    });
  });

  it("means local mode for missing or malformed settings", () => {
    for (const raw of [null, "x", {}, { supabaseUrl: "x.co", supabasePublishableKey: "k" }, { supabaseUrl: "https://x" }]) {
      expect(cloudConfigFrom(raw, origin)).toBeNull();
    }
  });
});
