import type { Story } from "../api";

/** A piece of a reply. `card` is set where a name opens a card. */
export interface Mention {
  text: string;
  card?: string;
}

const escaped = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Finds every name that has a card. The longest name wins, so "Ann Lee" isn't cut up at "Ann". */
export function nameFinder(names: Story["names"]): (text: string) => Mention[] {
  const cards = new Map(names.map(({ name, card }) => [name, card]));
  const patterns = [...cards.keys()]
    .sort((a, b) => b.length - a.length)
    .map((name) => {
      const first = name[0]!;
      // A description such as "the guard" may start a sentence.
      const start =
        first === first.toLowerCase() ? `[${escaped(first)}${escaped(first.toUpperCase())}]` : first;
      return start + escaped(name.slice(1)).replace(/['’]/g, "['’]");
    });
  if (patterns.length === 0) return (text) => [{ text }];
  const all = new RegExp(`(?<![\\p{L}\\p{N}])(?:${patterns.join("|")})(?![\\p{L}\\p{N}])`, "gu");
  const cardOf = (found: string) => {
    const plain = found.replace(/’/g, "'");
    for (const [name, card] of cards) {
      const known = name.replace(/’/g, "'");
      if (known === plain || known === plain[0]!.toLowerCase() + plain.slice(1)) return card;
    }
    return undefined;
  };
  return (text) => {
    const parts: Mention[] = [];
    let at = 0;
    for (const found of text.matchAll(all)) {
      if (found.index > at) parts.push({ text: text.slice(at, found.index) });
      parts.push({ text: found[0], card: cardOf(found[0]) });
      at = found.index + found[0].length;
    }
    if (at < text.length) parts.push({ text: text.slice(at) });
    return parts;
  };
}
