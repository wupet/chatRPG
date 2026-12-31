import { expect, it } from "vitest";

import { drawCover, MOTIFS, pickMotif } from "./covers";

it("draws every world differently, and the same world the same way", () => {
  const names = Array.from({ length: 60 }, (_, i) => `World ${i}`);
  expect(new Set(names.map((name) => drawCover(name, "Mystery", null))).size).toBe(60);
  expect(drawCover("A", "B", null)).toBe(drawCover("A", "B", null));
});

it("gives worlds of one genre the same kind of picture, unless a world asks for another", () => {
  expect(pickMotif("One", "Romance", null)).toBe(pickMotif("Two", "romance", null));
  expect(pickMotif("One", "Romance", "peaks")).toBe("peaks");
  expect(MOTIFS).toContain(pickMotif("One", "", "not a motif"));
});

it("spreads common genres over the motifs", () => {
  const genres = ["Fantasy", "Historical", "Horror", "Mystery", "Romance", "Science fiction"];
  expect(new Set(genres.map((genre) => pickMotif("Any", genre, null))).size).toBeGreaterThan(4);
});

it("never puts a world's own text into the picture", () => {
  const picture = decodeURIComponent(drawCover('"><script>x</script>', "<b>", "<i>"));
  expect(picture).not.toMatch(/script|<b>|<i>|NaN|undefined/);
});

it.each(MOTIFS)("%s is well formed", (motif) => {
  const picture = decodeURIComponent(drawCover("Any", "", motif));
  expect(picture).not.toMatch(/NaN|undefined/);
  expect(picture.length).toBeGreaterThan(400);
});
