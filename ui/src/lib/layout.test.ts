import { describe, expect, it } from "vitest";
import { isSidebarShortcut, parseSidebarPref } from "./layout";

const key = (k: string, mods: Partial<Record<"metaKey" | "ctrlKey" | "altKey" | "shiftKey", boolean>> = {}) => ({
  key: k,
  metaKey: false,
  ctrlKey: false,
  altKey: false,
  shiftKey: false,
  ...mods,
});

describe("sidebar layout", () => {
  it("defaults to expanded for anything unknown", () => {
    expect(parseSidebarPref("collapsed")).toBe("collapsed");
    expect(parseSidebarPref("expanded")).toBe("expanded");
    expect(parseSidebarPref(null)).toBe("expanded");
    expect(parseSidebarPref("weird")).toBe("expanded");
  });

  it("toggles on Cmd/Ctrl+B only", () => {
    expect(isSidebarShortcut(key("b", { metaKey: true }))).toBe(true);
    expect(isSidebarShortcut(key("B", { ctrlKey: true }))).toBe(true);
    expect(isSidebarShortcut(key("b"))).toBe(false);
    expect(isSidebarShortcut(key("b", { ctrlKey: true, shiftKey: true }))).toBe(false);
    expect(isSidebarShortcut(key("k", { metaKey: true }))).toBe(false);
  });
});
