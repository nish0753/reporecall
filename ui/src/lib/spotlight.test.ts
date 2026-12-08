import { describe, expect, it } from "vitest";
import { cursorOffset } from "./spotlight";

describe("cursorOffset", () => {
  it("is the pointer position relative to the card, in whole pixels", () => {
    expect(cursorOffset(130.6, 85.2, { left: 100, top: 40 })).toEqual({ x: "31px", y: "45px" });
  });
});
