import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";

import type { Move, Turn } from "../api";
import { to } from "../routes";
import { IconButton, Icon } from "../ui/icons";
import { Notice } from "../ui/Notice";
import { ChatDetails, ChatModel } from "./ChatDetails";
import { Composer } from "./Composer";
import { GrowingProse, Prose } from "./Prose";
import { useSmoothText } from "./useSmoothText";
import { useStory, type Live } from "./useStory";

export function StoryPage({ id }: { id: string }) {
  const page = useStory(id);
  const { story, live, blocked, notice, busy } = page;
  const [restored, setRestored] = useState<{ text: string } | null>(null);
  const [details, setDetails] = useState(false);
  const last = useRef<HTMLElement>(null);
  const opened = useRef(false);

  const title = story?.title;
  useEffect(() => {
    document.title = title ?? "Chat";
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
        <div className="turns">
          <Notice problem={blocked}>
            <button type="button" className="button" onClick={() => void page.open()}>
              Try again
            </button>
            <a className="link" href={to.chats}>
              Go to my chats
            </a>
          </Notice>
        </div>
      </Shell>
    );
  }
  if (!story) {
    return (
      <Shell>
        <div className="turns" aria-busy="true">
          <p className="visually-hidden">Opening the chat</p>
          <div className="skeleton" aria-hidden="true">
            <i /> <i /> <i /> <i /> <i />
          </div>
        </div>
      </Shell>
    );
  }

  const failed = live ? null : story.open_move;
  const lastIndex = live || failed ? -1 : story.turns.length - 1;
  const writing = live !== null && !live.saved;

  return (
    <Shell title={story.title} onDetails={() => setDetails(true)}>
      <div className="turns">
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
      </div>
      <footer className="dock">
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
        >
          <ChatModel model={story.model} onChoose={(model) => void page.change({ model })} />
        </Composer>
      </footer>
      {details && (
        <ChatDetails
          story={story}
          turnCount={story.turns.length - 1 + (live ? 1 : 0)}
          refresh={page.refreshDetails}
          onRenamed={page.renamed}
          onClose={() => setDetails(false)}
        />
      )}
    </Shell>
  );
}

function Shell({
  title,
  onDetails,
  children,
}: {
  title?: string;
  onDetails?: () => void;
  children: ReactNode;
}) {
  return (
    <main className="main story">
      <header className="story-head">
        <a className="icon-button back" href={to.chats} aria-label="My chats">
          <Icon name="back" />
        </a>
        <h1>{title}</h1>
        <div className="story-tools">
          {onDetails && <IconButton icon="more" label="Chat details" onClick={onDetails} />}
        </div>
      </header>
      {children}
    </main>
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
      <div className="reply">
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
      <i aria-hidden="true" /> <i aria-hidden="true" /> <i aria-hidden="true" />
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
