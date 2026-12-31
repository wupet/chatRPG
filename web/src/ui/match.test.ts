import { expect, it } from "vitest";

import { matches } from "./match";

it.each([
  ["", true],
  ["guild", true],
  ["COMEDY level", true],
  ["i'm", true],
  ["cafe", true],
  ["guild horror", false],
])("%s: %s", (search, expected) => {
  expect(matches(search, ["The Guild Says I’m Level Nine", "Comedy", "A café"])).toBe(expected);
});
