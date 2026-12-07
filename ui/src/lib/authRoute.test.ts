import { describe, expect, it } from "vitest";
import { authRoute, isAuthHash } from "./authRoute";

describe("authRoute", () => {
  it("routes signed-out visitors", () => {
    expect(authRoute("")).toBe("landing");
    expect(authRoute("#how-it-works")).toBe("landing");
    expect(authRoute("#/signup")).toBe("signup");
    expect(authRoute("#/signin")).toBe("signin");
    expect(authRoute("#/projects/demo/00_cheatsheet.md")).toBe("signin");
    expect(authRoute("#/nonsense")).toBe("landing");
  });
  it("knows which hashes are auth-only", () => {
    expect(isAuthHash("#/signin")).toBe(true);
    expect(isAuthHash("#/projects/demo/a.md")).toBe(false);
  });
});
