import { useEffect, useRef, useState, type RefObject } from "react";

import { api, problemOf, type Problem } from "../api";
import { Notice } from "../ui/Notice";

const LONGEST = 300;

interface Picked {
  turnId: number;
  words: string;
  /** Where the words are, inside the scrolling page. */
  left: number;
  top: number;
}

/** The selected words, if they are inside one turn of the story. */
function picked(page: HTMLElement): Picked | null {
  const selection = window.getSelection();
  const words = selection?.toString().trim() ?? "";
  if (!selection || selection.isCollapsed || !words || words.length > LONGEST) return null;
  const turnOf = (node: Node | null) =>
    (node instanceof Element ? node : node?.parentElement)?.closest<HTMLElement>("[data-turn]");
  const turn = turnOf(selection.anchorNode);
  if (!turn || !page.contains(turn) || turn !== turnOf(selection.focusNode)) return null;
  const at = selection.getRangeAt(0).getBoundingClientRect();
  const frame = page.getBoundingClientRect();
  return {
    turnId: Number(turn.dataset.turn),
    words,
    left: Math.min(Math.max(at.left - frame.left, 8), Math.max(frame.width - 328, 8)),
    top: at.bottom - frame.top + page.scrollTop + 8,
  };
}

/** Select words in the story to get a short explanation. It runs only when asked to. */
export function Lookup({
  storyId,
  page,
}: {
  storyId: string;
  page: RefObject<HTMLElement | null>;
}) {
  const [found, setFound] = useState<Picked | null>(null);
  const [asked, setAsked] = useState(false);
  const [answer, setAnswer] = useState<string | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const round = useRef(0);

  useEffect(() => {
    const close = () => {
      round.current += 1;
      setFound(null);
      setAsked(false);
      setAnswer(null);
      setProblem(null);
    };
    const selected = () => {
      // An open explanation stays until it is closed, whatever happens to the selection.
      if (box.current?.dataset.asked) return;
      setFound(page.current && picked(page.current));
    };
    const outside = (event: PointerEvent) => {
      if (box.current?.dataset.asked && !box.current.contains(event.target as Node)) close();
    };
    const escape = (event: KeyboardEvent) => event.key === "Escape" && close();
    document.addEventListener("selectionchange", selected);
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("selectionchange", selected);
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [page]);

  if (!found) return null;

  function explain({ turnId, words }: Picked) {
    const mine = ++round.current;
    setAsked(true);
    setProblem(null);
    api.lookUp(storyId, turnId, words).then(
      (reply) => mine === round.current && setAnswer(reply.text),
      (error: unknown) => mine === round.current && setProblem(problemOf(error)),
    );
  }

  return (
    <div
      ref={box}
      className="lookup"
      data-asked={asked || undefined}
      style={{ left: found.left, top: found.top }}
    >
      {!asked ? (
        <button
          type="button"
          className="button"
          onPointerDown={(event) => event.preventDefault()} // keeps the words selected
          onClick={() => explain(found)}
        >
          Explain
        </button>
      ) : (
        <div className="explanation" role="status">
          <strong>{found.words}</strong>
          {problem ? (
            <Notice problem={problem}>
              <button type="button" className="button" onClick={() => explain(found)}>
                Try again
              </button>
            </Notice>
          ) : (
            <p>{answer ?? "Looking it up…"}</p>
          )}
        </div>
      )}
    </div>
  );
}
