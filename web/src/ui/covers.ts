/**
 * Covers for worlds that don't bring a picture. The motif comes from the world's folder, or else
 * from its genre, so worlds of one genre look related. The colors and arrangement come from its
 * name, so no two worlds look the same.
 */
export const MOTIFS = [
  "arches",
  "leaves",
  "orbits",
  "peaks",
  "rays",
  "threads",
  "waves",
  "windows",
] as const;
export type Motif = (typeof MOTIFS)[number];

const W = 1200;
const H = 900;

function hash(text: string): number {
  let value = 2166136261;
  for (const letter of text) value = Math.imul(value ^ letter.codePointAt(0)!, 16777619);
  value = Math.imul(value ^ (value >>> 15), 2246822507);
  return (value ^ (value >>> 13)) >>> 0;
}

function dice(seed: number) {
  let state = seed;
  return (from: number, to: number) => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return from + (((t ^ (t >>> 14)) >>> 0) / 4294967296) * (to - from);
  };
}

/** Background, two middle tones, and a bright one. Chosen as sets, so they always go together. */
const PALETTES = [
  ["#14213d", "#28467a", "#7fa3d6", "#fca311"],
  ["#3d1c2e", "#7b2d4e", "#d9738f", "#ffe0b5"],
  ["#16302b", "#2f5d50", "#83b692", "#f7e7a9"],
  ["#2b1d0e", "#6f4518", "#d08c40", "#fff1d0"],
  ["#1d1a39", "#451952", "#ae445a", "#f39f5a"],
  ["#e8e2d0", "#c4b793", "#5f7470", "#b5432e"],
  ["#dbe7ee", "#9fbccc", "#3e6480", "#f0803c"],
  ["#0d1b1e", "#1f4e5f", "#79a8a9", "#f4f7f7"],
  ["#f3d9dc", "#d8a0ab", "#874c62", "#2c2a4a"],
  ["#22223b", "#4a4e69", "#9a8c98", "#f2e9e4"],
  ["#0b3954", "#087e8b", "#bfd7ea", "#ff5a5f"],
  ["#f6e7cb", "#e0a96d", "#8c3b2a", "#1f3b4d"],
  ["#2d0f0f", "#7a1f1f", "#c8553d", "#f7d9a3"],
  ["#d9ead3", "#8fbf8f", "#38665a", "#d1495b"],
  ["#10002b", "#3c096c", "#9d4edd", "#e0aaff"],
  ["#e4dff2", "#a79bd0", "#4b3f8c", "#e3a02f"],
  ["#1a1a1a", "#4d4d4d", "#a3a3a3", "#e63946"],
  ["#f4efe6", "#b7b7a4", "#6b705c", "#cb997e"],
  ["#003b36", "#0f766e", "#5eead4", "#fde68a"],
  ["#fbe3c8", "#f4a259", "#bc4b51", "#5b8e7d"],
] as const;

const n = (value: number) => Math.round(value);

const DRAW: Record<
  Motif,
  (roll: (from: number, to: number) => number, c: readonly string[]) => string
> = {
  arches(roll, c) {
    const width = roll(260, 380);
    const start = roll(-width, 0);
    let out = "";
    for (let i = 0; i < 6; i++) {
      const x = start + i * width;
      const top = roll(260, 420);
      const arch = (inset: number, fill: string) =>
        `<path d="M${n(x + inset)} ${H}V${n(top + width / 2)}a${n(width / 2 - inset)} ${n(width / 2 - inset)} 0 0 1 ${n(width - 2 * inset)} 0V${H}z" fill="${fill}"/>`;
      out += arch(12, c[1]!) + arch(46, c[2]!) + (i % 3 === 1 ? arch(84, c[3]!) : arch(84, c[0]!));
    }
    return out;
  },
  leaves(roll, c) {
    let out = "";
    for (let i = 0; i < 15; i++) {
      const size = roll(150, 330);
      const fill = c[i % 7 === 3 ? 3 : 1 + (i % 2)]!;
      out += `<g transform="translate(${n(roll(0, W))} ${n(roll(0, H))}) rotate(${n(roll(0, 360))})"><path d="M0 0Q${n(size / 2)} ${n(-size / 2)} ${n(size)} 0 ${n(size / 2)} ${n(size / 2)} 0 0z" fill="${fill}"/><path d="M0 0H${n(size * 0.85)}" stroke="${c[0]}" stroke-width="5"/></g>`;
    }
    return out;
  },
  orbits(roll, c) {
    const x = roll(350, 850);
    const y = roll(320, 580);
    const tilt = n(roll(-35, 35));
    let out = "";
    for (let i = 0; i < 40; i++)
      out += `<circle cx="${n(roll(0, W))}" cy="${n(roll(0, H))}" r="${n(roll(2, 5))}" fill="${c[2]}"/>`;
    for (let i = 4; i > 0; i--)
      out += `<ellipse cx="${n(x)}" cy="${n(y)}" rx="${i * 170}" ry="${i * 62}" transform="rotate(${tilt} ${n(x)} ${n(y)})" fill="none" stroke="${c[i % 2 ? 2 : 1]}" stroke-width="7"/>`;
    return `${out}<circle cx="${n(x)}" cy="${n(y)}" r="${n(roll(90, 135))}" fill="${c[3]}"/><circle cx="${n(x + 330)}" cy="${n(y + roll(-120, 120))}" r="${n(roll(26, 48))}" fill="${c[2]}"/>`;
  },
  peaks(roll, c) {
    let out = `<circle cx="${n(roll(250, 950))}" cy="${n(roll(200, 330))}" r="${n(roll(70, 125))}" fill="${c[3]}"/>`;
    [c[2]!, c[1]!, c[0]!].forEach((fill, layer) => {
      const base = 420 + layer * 150;
      let path = `M0 ${H}V${n(base + roll(-60, 60))}`;
      for (let x = 150; x <= W + 150; x += 150)
        path += `L${x} ${n(base + ((x / 150) % 2 ? -1 : 1) * roll(40, 140))}`;
      out += `<path d="${path}V${H}z" fill="${fill}" ${layer === 2 ? `stroke="${c[1]}" stroke-width="6"` : ""}/>`;
    });
    return out;
  },
  rays(roll, c) {
    const x = roll(300, 900);
    const y = roll(560, 820);
    const count = n(roll(9, 14)) * 2;
    let out = "";
    for (let i = 0; i < count; i += 2) {
      const at = (step: number) => {
        const angle = (step / count) * 2 * Math.PI;
        return `${n(x + Math.cos(angle) * 1700)} ${n(y + Math.sin(angle) * 1700)}`;
      };
      out += `<path d="M${n(x)} ${n(y)}L${at(i)} ${at(i + 1)}z" fill="${c[1]}"/>`;
    }
    const r = roll(150, 220);
    return `${out}<circle cx="${n(x)}" cy="${n(y)}" r="${n(r * 1.45)}" fill="${c[2]}"/><circle cx="${n(x)}" cy="${n(y)}" r="${n(r)}" fill="${c[3]}"/>`;
  },
  threads(roll, c) {
    let out = "";
    for (let i = 0; i < 17; i++) {
      const fill = c[i % 6 === 2 ? 3 : 1 + (i % 2)];
      out += `<path d="M-20 ${n(roll(0, H))}C${n(roll(200, 500))} ${n(roll(-200, 1100))} ${n(roll(700, 1000))} ${n(roll(-200, 1100))} ${W + 20} ${n(roll(0, H))}" fill="none" stroke="${fill}" stroke-width="${n(roll(6, 26))}"/>`;
    }
    return out;
  },
  waves(roll, c) {
    let out = `<circle cx="${n(roll(200, 1000))}" cy="${n(roll(170, 280))}" r="${n(roll(80, 130))}" fill="${c[3]}"/>`;
    const length = roll(260, 420);
    for (let i = 0; i < 6; i++) {
      const y = 330 + i * 100;
      let path = `M${n(roll(-length, 0) - length)} ${y}q${n(length / 4)} -70 ${n(length / 2)} 0`;
      for (let x = 0; x < W + 3 * length; x += length / 2) path += `t${n(length / 2)} 0`;
      out += `<path d="${path}V${H + 100}H-900z" fill="${c[i % 2 ? 2 : 1]}"/>`;
    }
    return out;
  },
  windows(roll, c) {
    let out = "";
    let x = roll(-80, 0);
    while (x < W) {
      const columns = n(roll(2, 4));
      const width = columns * 62 + 38;
      const top = roll(120, 520);
      out += `<path d="M${n(x)} ${H}V${n(top)}h${width}V${H}z" fill="${c[1]}"/>`;
      for (let row = top + 40; row < H; row += 82)
        for (let column = 0; column < columns; column++)
          out += `<path d="M${n(x + 38 + column * 62)} ${n(row)}h24v42h-24z" fill="${roll(0, 1) < 0.28 ? c[3] : c[2]}"/>`;
      x += width + roll(8, 36);
    }
    return out;
  },
};

/** Chosen by trying many, so that common genres spread out over the motifs. */
const SPREAD = "5547400";

export function pickMotif(world: string, genre: string, motif: string | null): Motif {
  const known = MOTIFS.find((name) => name === motif);
  return known ?? MOTIFS[hash(SPREAD + (genre || world).toLowerCase()) % MOTIFS.length]!;
}

export function drawCover(world: string, genre: string, motif: string | null): string {
  const palette = PALETTES[hash(`${world} palette`) % PALETTES.length]!;
  const drawn = DRAW[pickMotif(world, genre, motif)](dice(hash(world)), palette);
  const mirrored = hash(`${world} mirror`) % 2 === 1;
  const shapes = mirrored ? `<g transform="matrix(-1 0 0 1 ${W} 0)">${drawn}</g>` : drawn;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}"><rect width="${W}" height="${H}" fill="${palette[0]}"/>${shapes}</svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
}
