import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, it } from "vitest";

const src = join(import.meta.dirname);
const tokens = readFileSync(join(src, "tokens.css"), "utf8");

it("keeps every color in tokens.css", () => {
  const files = readdirSync(src, { recursive: true, encoding: "utf8" }).filter(
    // covers.ts draws pictures, which have palettes of their own
    (name) => /\.(css|tsx?)$/.test(name) && !/tokens|covers|schema|\.test\./.test(name),
  );
  expect(files.length).toBeGreaterThan(10);
  for (const name of files) {
    const text = readFileSync(join(src, name), "utf8");
    expect(text.match(/#[0-9a-f]{3,8}\b(?=[;,)\s"'])|\b(rgba?|hsla?|oklch)\(/gi) ?? [], name).toEqual([]);
  }
});

function color(name: string, theme: 0 | 1): string {
  const value = new RegExp(`--${name}: ([^;]+);`).exec(tokens)?.[1] ?? "";
  const other = /^var\(--([\w-]+)\)$/.exec(value)?.[1];
  return other ? color(other, theme) : value.match(/#[0-9a-f]{6}/g)![theme]!;
}
function light(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((at) => {
    const part = parseInt(hex.slice(at, at + 2), 16) / 255;
    return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
}
function contrast(one: string, two: string): number {
  const [low, high] = [light(one), light(two)].sort((a, b) => a - b);
  return (high! + 0.05) / (low! + 0.05);
}

it.each([
  ["ink", "page", 7],
  ["ink", "hover", 7],
  ["ink", "caution", 7],
  ["muted", "page", 4.5],
  ["muted", "side", 4.5],
  ["muted", "hover", 4.5],
  ["muted", "raised", 4.5],
  ["story-ink", "story-page", 7],
  ["mine-ink", "mine", 7],
  ["story-ink", "panel", 7],
  ["on-accent", "accent", 4.5],
  ["on-danger", "danger", 4.5],
  ["danger", "raised", 4.5],
  ["accent", "page", 3],
  ["control", "page", 3],
  ["control", "raised", 3],
])("%s on %s is readable in light and dark", (front, back, least) => {
  for (const theme of [0, 1] as const)
    expect(contrast(color(front, theme), color(back, theme))).toBeGreaterThanOrEqual(least);
});
