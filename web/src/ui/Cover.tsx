import { useMemo } from "react";

import type { CoverInfo } from "../api";
import { drawCover } from "./covers";

/** Decoration: the title is always beside it, so screen readers skip it. */
export function Cover({ cover }: { cover: CoverInfo }) {
  const { url, world, genre, motif } = cover;
  const source = useMemo(() => url ?? drawCover(world, genre, motif), [url, world, genre, motif]);
  return <img className="cover" src={source} alt="" />;
}
