import { useEffect, useEffectEvent, useRef, useState } from "react";

import { advance, wholeWords } from "./smooth";

const calm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Returns the part of `text` to show now. `alreadySeen` characters appear at once, which is what
 * a page that joins partway through needs.
 */
export function useSmoothText(
  text: string,
  complete: boolean,
  alreadySeen: number,
  onAllShown: () => void,
): string {
  const [count, setCount] = useState(() => wholeWords(text, alreadySeen, complete));
  const position = useRef(alreadySeen);
  const lastFrame = useRef<number | null>(null); // empty while there is nothing to show
  const allShown = useEffectEvent(onAllShown);

  useEffect(() => {
    let frame = requestAnimationFrame(function draw(now) {
      const seconds = lastFrame.current === null ? 0 : (now - lastFrame.current) / 1000;
      lastFrame.current = now;
      position.current = calm()
        ? text.length
        : advance(Math.max(position.current, alreadySeen), text.length, seconds);
      setCount(wholeWords(text, position.current, complete));
      if (position.current < text.length) frame = requestAnimationFrame(draw);
      else lastFrame.current = null;
    });
    return () => cancelAnimationFrame(frame);
  }, [text, complete, alreadySeen]);

  const done = complete && count >= text.length;
  useEffect(() => {
    if (done) allShown();
  }, [done]);

  return text.slice(0, count);
}
