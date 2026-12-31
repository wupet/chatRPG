import { expect, it } from "vitest";

import { panelLines } from "./panel";

it("reads a paragraph of bracketed lines as a panel", () => {
  expect(panelLines("[Name: Ada]\n[Fuel: 40%]")).toEqual(["Name: Ada", "Fuel: 40%"]);
  expect(panelLines("[Signal lost]")).toEqual(["Signal lost"]);
  expect(panelLines("[Fuel: 4] [Air: 7]")).toEqual(["Fuel: 4", "Air: 7"]);
});

it.each(["He reads [Level: 9] aloud.", "[One]\nand then", "[", "[]", "[One] and [", "[Level] rose to [10]", "Plain"])(
  "leaves %j as prose",
  (text) => expect(panelLines(text)).toBeNull(),
);

it("shows a panel while its last line is still being written", () => {
  expect(panelLines("[Name: Ada]\n[Fue", true)).toEqual(["Name: Ada", "Fue"]);
  expect(panelLines("[Name: Ada\n[Fue", true)).toBeNull();
  expect(panelLines("[The sign] swings", true)).toBeNull();
  expect(panelLines("[", true)).toEqual([]);
});
