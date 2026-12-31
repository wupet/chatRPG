/** A piece of a reply. Models mark stress with stars, whatever they are told. */
export interface Run {
  text: string;
  stressed: boolean;
}

/**
 * Splits text at *stressed words*. While the text is `growing`, an open star already counts, so
 * nothing changes on the page when the closing one arrives.
 */
export function emphasis(text: string, growing = false): Run[] {
  const runs: Run[] = [];
  const mark = growing
    ? /(?<![*\w])(\*{1,3})(?=[^\s*])([^*\n]*?)(?:(?<=\S)\1(?![*\w])|$)/g
    : /(?<![*\w])(\*{1,3})(?=[^\s*])([^*\n]*?)(?<=\S)\1(?![*\w])/g;
  let at = 0;
  for (const found of text.matchAll(mark)) {
    if (found.index > at) runs.push({ text: text.slice(at, found.index), stressed: false });
    if (found[2]) runs.push({ text: found[2], stressed: true });
    at = found.index + found[0].length;
  }
  if (at < text.length) runs.push({ text: text.slice(at), stressed: false });
  return runs;
}
