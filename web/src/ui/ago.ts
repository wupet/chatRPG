const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["day", 86_400],
  ["hour", 3_600],
  ["minute", 60],
];
const words = new Intl.RelativeTimeFormat("en", { numeric: "auto" });

/** "2 hours ago", or a date once it is more than a week. */
export function ago(when: string | null, now = Date.now()): string {
  if (!when) return "";
  const then = new Date(when);
  const seconds = (now - then.getTime()) / 1000;
  if (seconds > 7 * 86_400) return then.toLocaleDateString("en", { dateStyle: "medium" });
  for (const [unit, size] of UNITS) {
    if (seconds >= size) return words.format(-Math.floor(seconds / size), unit);
  }
  return "Just now";
}
