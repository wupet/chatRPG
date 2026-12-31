import { describe, expect, it } from "vitest";

import { advance, wholeWords } from "./smooth";

describe("advance", () => {
  it("shows everything in the end, and never more than has arrived", () => {
    let shown = 0;
    for (let frame = 0; frame < 600; frame++) {
      const next = advance(shown, 400, 1 / 60);
      expect(next).toBeGreaterThanOrEqual(shown);
      expect(next).toBeLessThanOrEqual(400);
      shown = next;
    }
    expect(shown).toBe(400);
  });

  it("goes faster when more is waiting", () => {
    expect(advance(0, 2000, 1 / 60)).toBeGreaterThan(advance(0, 50, 1 / 60));
  });

  it("catches up at once after the tab was in the background", () => {
    expect(advance(10, 5000, 30)).toBe(5000);
  });
});

describe("wholeWords", () => {
  const text = "The door opens.";
  it("steps back to a word boundary", () => {
    expect(text.slice(0, wholeWords(text, 6, false))).toBe("The ");
    expect(text.slice(0, wholeWords(text, 8, false))).toBe("The door");
  });
  it("holds back a last word that may still be growing", () => {
    expect(text.slice(0, wholeWords(text, 99, false))).toBe("The door ");
    expect(wholeWords("The door ", 9, false)).toBe(9);
  });
  it("shows the last word once the reply is complete", () => {
    expect(wholeWords(text, 99, true)).toBe(text.length);
    expect(text.slice(0, wholeWords(text, 13, true))).toBe("The door ");
  });
  it("shows nothing before the first word is whole", () => {
    expect(wholeWords("Extraordinary", 5, false)).toBe(0);
  });
});
