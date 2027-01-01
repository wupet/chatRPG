import { describe, expect, it } from "vitest";

import { nameFinder } from "./names";

const find = nameFinder([
  { name: "Ann", card: "e1" },
  { name: "Ann Lee", card: "e1" },
  { name: "the guard", card: "e2" },
  { name: "O'Neil", card: "e3" },
]);
const cards = (text: string) =>
  find(text)
    .filter((part) => part.card)
    .map((part) => [part.text, part.card]);

describe("nameFinder", () => {
  it("finds whole names only, and the longest one", () => {
    expect(cards("Ann Lee waves. Annabel doesn't, but Ann's dog does.")).toEqual([
      ["Ann Lee", "e1"],
      ["Ann", "e1"],
    ]);
  });
  it("finds a description at the start of a sentence, and either apostrophe", () => {
    expect(cards("The guard nods at O’Neil.")).toEqual([
      ["The guard", "e2"],
      ["O’Neil", "e3"],
    ]);
  });
  it("keeps every letter", () => {
    const text = "So Ann, the guard and Ann Lee left.";
    expect(
      find(text)
        .map((part) => part.text)
        .join(""),
    ).toBe(text);
    expect(nameFinder([])(text)).toEqual([{ text }]);
  });
});
