import { describe, expect, it } from "vitest";
import { nextPref, parsePref, resolveTheme } from "./theme";

describe("theme", () => {
  it("parses saved preferences, defaulting to system", () => {
    expect(parsePref("dark")).toBe("dark");
    expect(parsePref("light")).toBe("light");
    for (const raw of [null, undefined, "", "blue", "system"]) expect(parsePref(raw)).toBe("system");
  });

  it("resolves system against the OS setting", () => {
    expect(resolveTheme("system", true)).toBe("dark");
    expect(resolveTheme("system", false)).toBe("light");
    expect(resolveTheme("light", true)).toBe("light");
    expect(resolveTheme("dark", false)).toBe("dark");
  });

  it("cycles system → light → dark → system", () => {
    expect(nextPref("system")).toBe("light");
    expect(nextPref("light")).toBe("dark");
    expect(nextPref("dark")).toBe("system");
  });
});
