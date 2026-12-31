import { expect, it } from "vitest";

import { ago } from "./ago";

const now = Date.parse("2026-12-30T12:00:00Z");

it.each([
  [null, ""],
  ["2026-12-30T11:59:40Z", "Just now"],
  ["2026-12-30T11:30:00Z", "30 minutes ago"],
  ["2026-12-30T09:00:00Z", "3 hours ago"],
  ["2026-12-29T09:00:00Z", "yesterday"],
  ["2026-12-01T09:00:00Z", "Dec 1, 2026"],
])("%s is %s", (when, expected) => {
  expect(ago(when, now)).toBe(expected);
});
