import { expect, it } from "vitest";

import { emphasis } from "./emphasis";

const seen = (text: string, growing = false) =>
  emphasis(text, growing)
    .map((run) => (run.stressed ? `<${run.text}>` : run.text))
    .join("");

it("turns stars into stress", () => {
  expect(seen("I said *now*, not **later**.")).toBe("I said <now>, not <later>.");
  expect(seen("*All of it.*")).toBe("<All of it.>");
});
it("leaves other stars alone", () => {
  for (const text of ["2 * 3 * 4", "a*b*c", "* * *", "***", "one *open", "5* hotel"])
    expect(seen(text)).toBe(text);
});
it("stresses words before their closing star arrives", () => {
  expect(seen("He was *very", true)).toBe("He was <very>");
  expect(seen("He was *very sure", true)).toBe("He was <very sure>");
  expect(seen("He was *very* sure", true)).toBe("He was <very> sure");
});
