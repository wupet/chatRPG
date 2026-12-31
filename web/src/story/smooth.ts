/**
 * Models send text in uneven bursts. This decides how much of it to show on each frame, so that
 * words arrive at an even pace that speeds up gently when a lot is waiting.
 */

const STEADY = 55; // characters per second when little is waiting
const CATCH_UP_SECONDS = 0.8; // roughly how far behind the model the page may run
const LONG_PAUSE = 1; // seconds without a frame, as when the tab was in the background

export function advance(shown: number, arrived: number, seconds: number): number {
  if (seconds > LONG_PAUSE) return arrived;
  const waiting = arrived - shown;
  const speed = Math.max(STEADY, waiting / CATCH_UP_SECONDS);
  return Math.min(arrived, shown + speed * seconds);
}

/** Never show part of a word: step back to the last space, unless this is all there will be. */
export function wholeWords(text: string, count: number, complete: boolean): number {
  const limit = Math.floor(count);
  if (complete && limit >= text.length) return text.length;
  if (limit >= text.length && /\s$/.test(text)) return text.length;
  if (/\s/.test(text[limit] ?? "")) return limit;
  for (let at = limit; at > 0; at--) if (/\s/.test(text[at - 1]!)) return at;
  return 0;
}
