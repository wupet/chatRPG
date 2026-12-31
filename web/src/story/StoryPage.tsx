import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";

import type { Move, Turn } from "../api";
import { ModelMenu } from "../ModelMenu";
import { Notice } from "../Notice";
import { Composer } from "./Composer";
import { GrowingProse, Prose } from "./Prose";
import { useSmoothText } from "./useSmoothText";
import { useStory, type Live } from "./useStory";

export function StoryPage({ id }: { id: string }) {
  const page = useStory(id);
  const { story, live, blocked, notice, busy } = page;
  const [restored, setRestored] = useState<{ text: string } | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const last = useRef<HTMLElement>(null);
  const opened = useRef(false);

  const title = story?.title;
  useEffect(() => {
    document.title = title ?? "Stories";
  }, [title]);

  // Bring a new turn to the top once, then leave the page still while it fills in.
  const liveMove = live?.move.id;
  const ready = story !== null;
  useLayoutEffect(() => {
    if (!ready) return;
    const first = !opened.current;
    opened.current = true;
    if (!first && liveMove === undefined) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    last.current?.scrollIntoView({ block: "start", behavior: first || calm ? "instant" : "smooth" });
  }, [ready, liveMove]);

  if (blocked && !story) {
    return (
      <Shell>
        <main className="lone">
          <Notice problem={blocked}>
            <button type="button" className="button" onClick={() => void page.open()}>
              Try again
            </button>
            <a className="link" href="#/">
              Back to your stories
            </a>
          </Notice>
        </main>
      </Shell>
    );
  }
  if (!story) {
    return (
      <Shell>
        <main className="story" aria-busy="true">
          <p className="visually-hidden">Opening the story</p>
          <div className="turn skeleton" aria-hidden="true">
            <div className="reply">
              <i /> <i /> <i /> <i /> <i />
            </div>
          </div>
        </main>
      </Shell>
    );
  }

  const failed = live ? null : story.open_move;
  const lastIndex = live || failed ? -1 : story.turns.length - 1;
  const writing = live !== null && !live.saved;

  return (
    <Shell title={story.title} turn={story.turns.length - 1 + (live ? 1 : 0)}>
      <main className="story">
        {story.turns.map((turn, index) => (
          <SavedTurn key={turn.id} turn={turn} last={index === lastIndex ? last : undefined} />
        ))}
        {live && (
          <article className="turn latest" ref={last}>
            <PlayerMove text={live.move.input} />
            <LiveReply
              key={live.move.id}
              live={live}
              onFirstWord={page.firstWordShown}
              onAllShown={page.settled}
            />
          </article>
        )}
        {failed && (
          <article className="turn latest" ref={last}>
            <PlayerMove text={failed.input} />
            <FailedReply
              move={failed}
              busy={busy}
              onRetry={() => void page.retry(failed)}
              onChange={async () => {
                if (await page.discard(failed)) setRestored({ text: failed.input });
              }}
            />
          </article>
        )}
        <div ref={end} className="story-end" />
      </main>
      <footer className="dock">
        <MoreBelow end={end} />
        {notice && (
          <Notice problem={notice}>
            <button type="button" className="link" onClick={page.dismiss}>
              Dismiss
            </button>
          </Notice>
        )}
        <Composer
          storyId={id}
          restored={restored}
          writing={writing}
          waitingFor={
            failed ? "Try the last move again, or change it, before you send another" : null
          }
          onSend={page.send}
          onStop={page.stop}
        />
      </footer>
    </Shell>
  );
}

function Shell({ title, turn, children }: { title?: string; turn?: number; children: ReactNode }) {
  return (
    <div className="page">
      <header className="bar">
        <a className="link" href="#/">
          Stories
        </a>
        <h1>
          {title}
          {!!turn && <span className="turn-count">Turn {turn}</span>}
        </h1>
        <ModelMenu />
      </header>
      {children}
    </div>
  );
}

function PlayerMove({ text }: { text: string }) {
  return (
    <div className="move">
      <p>
        <span className="visually-hidden">Your move: </span>
        {text}
      </p>
    </div>
  );
}

function SavedTurn({ turn, last }: { turn: Turn; last?: React.RefObject<HTMLElement | null> }) {
  return (
    <article className={last ? "turn latest" : "turn"} ref={last}>
      {turn.input !== null && <PlayerMove text={turn.input} />}
      <div className={turn.input === null ? "reply opening" : "reply"}>
        <Prose text={turn.reply} />
      </div>
    </article>
  );
}

function LiveReply({
  live,
  onFirstWord,
  onAllShown,
}: {
  live: Live;
  onFirstWord: () => void;
  onAllShown: () => void;
}) {
  const shown = useSmoothText(live.text, live.saved !== null, live.alreadySeen, onAllShown);
  const started = shown !== "";
  const reported = useRef(false);
  useEffect(() => {
    if (started && !reported.current) {
      reported.current = true;
      onFirstWord();
    }
  }, [started, onFirstWord]);

  return (
    <div className="reply" aria-busy={!live.saved}>
      <GrowingProse text={shown} />
      {!live.connected ? (
        <p className="status" role="status">
          Lost touch with the app. Reconnecting…
        </p>
      ) : (
        !started && <Waiting />
      )}
    </div>
  );
}

function Waiting() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setSeconds((now) => now + 1), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return (
    <div className="waiting">
      <span className="nib" aria-hidden="true" />
      <p className="status" role="status">
        {seconds < 5 ? (
          <span className="visually-hidden">Writing</span>
        ) : (
          <>
            Waiting for the first word
            <span aria-hidden="true">, {seconds} seconds so far</span>
          </>
        )}
      </p>
    </div>
  );
}

function FailedReply({
  move,
  busy,
  onRetry,
  onChange,
}: {
  move: Move;
  busy: boolean;
  onRetry: () => void;
  onChange: () => void;
}) {
  if (!move.problem) return null;
  return (
    <div className="reply">
      {move.partial && (
        <div className="unfinished">
          <Prose text={move.partial} />
        </div>
      )}
      <Notice problem={move.problem}>
        <button type="button" className="button" disabled={busy} onClick={onRetry}>
          Try again
        </button>
        <button type="button" className="link" disabled={busy} onClick={onChange}>
          Change my move
        </button>
      </Notice>
    </div>
  );
}

/** Says that the text goes on below the edge, since the page doesn't scroll by itself. */
function MoreBelow({ end }: { end: React.RefObject<HTMLDivElement | null> }) {
  const [below, setBelow] = useState(false);
  useEffect(() => {
    const target = end.current;
    if (!target) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry) setBelow(!entry.isIntersecting && entry.boundingClientRect.top > 0);
    });
    observer.observe(target);
    return () => observer.disconnect();
  }, [end]);
  if (!below) return null;
  return (
    <button
      type="button"
      className="more"
      onClick={() => window.scrollBy({ top: window.innerHeight * 0.6, behavior: "smooth" })}
    >
      More below
    </button>
  );
}
