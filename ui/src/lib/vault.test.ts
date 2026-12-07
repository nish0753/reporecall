import { describe, expect, it } from "vitest";
import type { CrossQuestion } from "../api";
import {
  assetUrl,
  entryKey,
  fileLabel,
  fromHash,
  githubUrl,
  isJustAdded,
  noteName,
  orderFiles,
  protectDunders,
  parseCodeRef,
  resolveRelative,
  toHash,
  trackNewEntries,
  visibleFiles,
} from "./vault";

const cq = (timestamp: string, question: string): CrossQuestion => ({
  timestamp,
  step_ref: "General",
  question,
  answer: "a",
});

describe("hash routing", () => {
  it("round-trips nested and flat selections", () => {
    const wf = { space: "projects" as const, folder: "demo", path: "02_workflows/login.md" };
    expect(fromHash(toHash(wf))).toEqual(wf);
    const note = { space: "notes" as const, folder: "", path: "2026-12-07_caching.md" };
    expect(toHash(note)).toBe("#/notes/_/2026-12-07_caching.md");
    expect(fromHash(toHash(note))).toEqual(note);
    expect(fromHash("#/secrets/x/y.md")).toBeNull();
  });
});

describe("assets and links", () => {
  it("builds asset URLs, using _ for the flat notes folder", () => {
    expect(assetUrl("projects", "demo", "diagrams/hld.png")).toBe(
      "/api/vault/assets/projects/demo/diagrams/hld.png",
    );
    expect(assetUrl("notes", "", "diagrams/x.png", true)).toBe(
      "/api/vault/assets/notes/_/diagrams/x.png?download=true",
    );
  });

  it("resolves relative image paths against the document directory", () => {
    expect(resolveRelative("01_architecture.md", "diagrams/hld.png")).toBe("diagrams/hld.png");
    expect(resolveRelative("02_workflows/login.md", "../diagrams/lld.png")).toBe(
      "diagrams/lld.png",
    );
    expect(resolveRelative("a.md", "../../etc/passwd")).toBeNull();
    expect(resolveRelative("a.md", "https://example.com/x.png")).toBeNull();
  });

  it("parses code refs and links them to GitHub at the ingested commit", () => {
    const ref = parseCodeRef("app/service.py:5-6")!;
    expect(ref).toEqual({ path: "app/service.py", start: 5, end: 6, raw: "app/service.py:5-6" });
    expect(parseCodeRef("localhost:8080")).toBeNull();
    expect(parseCodeRef("just words")).toBeNull();
    const meta = {
      repo_url: "https://github.com/me/demo",
      branch: "main",
      last_commit_sha: "abc123",
      updated_at: null,
    };
    expect(githubUrl(meta, ref)).toBe(
      "https://github.com/me/demo/blob/abc123/app/service.py#L5-L6",
    );
    expect(githubUrl(null, ref)).toBeNull();
  });
});

describe("labels", () => {
  it("labels vault files for the sidebar", () => {
    expect(fileLabel("00_cheatsheet.md")).toBe("Cheatsheet");
    expect(fileLabel("resume.pdf")).toBe("Resume PDF");
    expect(fileLabel("02_workflows/user-login.md")).toBe("User login");
    expect(fileLabel("01_consistent-hashing.md")).toBe("01 · Consistent hashing");
    expect(noteName("2026-12-07_cap-theorem.md")).toEqual({
      date: "2026-12-07",
      title: "Cap theorem",
    });
    expect(
      orderFiles("resume", ["grill_questions.md", "resume.pdf", "project_recall_map.md", "resume_parsed.md"]),
    ).toEqual(["resume_parsed.md", "project_recall_map.md", "grill_questions.md", "resume.pdf"]);
    expect(visibleFiles(["manifest.json", "diagrams/hld.png", "00_cheatsheet.md"])).toEqual([
      "00_cheatsheet.md",
    ]);
  });
});

describe("just added via MCP", () => {
  const now = Date.parse("2026-12-07T12:00:00Z");

  it("does not badge old entries on first load, but badges fresh ones", () => {
    const old = cq("2026-12-07T11:00:00Z", "old?");
    const fresh = cq("2026-12-07T11:59:50Z", "fresh?");
    const added = trackNewEntries(null, [old, fresh], now);
    expect(isJustAdded(added.get(entryKey(old)), now)).toBe(false);
    expect(isJustAdded(added.get(entryKey(fresh)), now)).toBe(true);
  });

  it("badges entries that appear after an SSE refresh for 30 seconds", () => {
    const old = cq("2026-12-07T11:00:00Z", "old?");
    const first = trackNewEntries(null, [old], now);
    const arrived = cq("2026-12-07T11:00:00Z", "new?"); // clock skew doesn't matter
    const second = trackNewEntries(first, [old, arrived], now + 1000);
    expect(isJustAdded(second.get(entryKey(arrived)), now + 1000)).toBe(true);
    expect(isJustAdded(second.get(entryKey(arrived)), now + 31_000)).toBe(false);
    expect(isJustAdded(second.get(entryKey(old)), now + 1000)).toBe(false);
  });
});

describe("protectDunders", () => {
  it("escapes dunders in prose but not in code or real bold", () => {
    expect(protectDunders("Honour __html__ and __init__.")).toBe(
      "Honour \\_\\_html\\_\\_ and \\_\\_init\\_\\_.",
    );
    expect(protectDunders("call `__html__` here")).toBe("call `__html__` here");
    expect(protectDunders("```py\ndef __init__(self):\n```")).toBe("```py\ndef __init__(self):\n```");
    expect(protectDunders("**bold** stays")).toBe("**bold** stays");
    expect(protectDunders("snake__case__name")).toBe("snake__case__name");
  });
});
