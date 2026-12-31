const GROUPS = /^(\[[^[\]]+\]\s*)+$/;
const UNFINISHED = /^(\[[^[\]]+\]\s*)*\[[^[\]]*$/;

/**
 * A paragraph made only of [bracketed] pieces is an on-screen readout, such as a status window, a
 * phone display or a ship's console. It works for any genre and changes no text.
 */
export function panelLines(text: string, growing = false): string[] | null {
  const lines = text
    .trim()
    .split("\n")
    .map((line) => line.trim());
  const whole = lines.every(
    (line, index) =>
      GROUPS.test(line) || (growing && index === lines.length - 1 && UNFINISHED.test(line)),
  );
  return whole ? lines.flatMap((line) => line.match(/[^[\]]*[^[\]\s][^[\]]*/g) ?? []) : null;
}
