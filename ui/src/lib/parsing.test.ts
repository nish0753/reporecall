import { describe, expect, it } from "vitest";
import cases from "../../../tests/fixtures/parsing/cases.json";
import expected from "../../../tests/fixtures/parsing/expected.json";
import { parseDocument } from "./parsing";

// Shared with tests/test_parsing_fixtures.py: expected.json is the Python parser's output.
const sources = import.meta.glob<string>("../../../tests/fixtures/parsing/*.md", {
  query: "?raw",
  import: "default",
  eager: true,
});
const read = (file: string) => sources[`../../../tests/fixtures/parsing/${file}`];

describe("parseDocument matches the Python parser", () => {
  it.each(cases)("$path ($file)", ({ file, path }) => {
    expect(parseDocument(path, read(file))).toEqual((expected as Record<string, unknown>)[path]);
  });
});

describe("renderCrossQuestions", () => {
  it("renders rows like storage/revision.py and parses back", async () => {
    const { renderCrossQuestions, parseCrossQuestions } = await import("./parsing");
    const text = renderCrossQuestions("sample-app", [
      { created_at: "2026-12-07T10:00:00.123+00:00", step_ref: "s#1", question: "Why?", answer: "Because." },
    ]);
    expect(text).toBe(
      "# Cross-Questions: sample-app\n\n## [2026-12-07T10:00:00Z] s#1\n\n**Q:** Why?\n\n**A:** Because.\n\n---\n\n",
    );
    expect(parseCrossQuestions(text)).toEqual([
      { timestamp: "2026-12-07T10:00:00Z", step_ref: "s#1", question: "Why?", answer: "Because." },
    ]);
  });
});
