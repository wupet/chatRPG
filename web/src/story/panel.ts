/**
 * A paragraph whose every line is in square brackets is an on-screen readout, such as a status
 * window, a phone display or a ship's console. It works for any genre and changes no text.
 */
export function panelLines(text: string, growing = false): string[] | null {
  const lines = text
    .trim()
    .split("\n")
    .map((line) => line.trim());
  const whole = lines.every((line, index) => {
    const unfinished = growing && index === lines.length - 1;
    return line.startsWith("[") && (unfinished || (line.length > 2 && line.endsWith("]")));
  });
  return whole ? lines.map((line) => line.replace(/^\[|\]$/g, "")) : null;
}
