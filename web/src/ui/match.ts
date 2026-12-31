const plain = (text: string) =>
  text
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/[‘’]/g, "'")
    .toLowerCase();

/** True when every word of the search is somewhere in the texts. Ignores case and accents. */
export function matches(search: string, texts: string[]): boolean {
  const within = plain(texts.join("\n"));
  return plain(search)
    .split(/\s+/)
    .every((word) => within.includes(word));
}
