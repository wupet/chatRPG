import { expect, it } from "vitest";

import { DEFAULTS, readPreferences } from "./preferences";

it("falls back to the defaults for anything missing or broken", () => {
  for (const saved of [null, "", "{", "null", "7", '{"text":"big","interface":null,"face":"x"}'])
    expect(readPreferences(saved)).toEqual(DEFAULTS);
});

it("keeps what was saved, within limits", () => {
  const saved = JSON.stringify({ text: 900, interface: 120, face: "sans", collapsed: true });
  expect(readPreferences(saved)).toEqual({
    text: 26,
    interface: 120,
    face: "sans",
    theme: "system",
    collapsed: true,
  });
});
