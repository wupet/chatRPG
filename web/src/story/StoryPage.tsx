import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode, type Ref } from "react";

import {
  api,
  problemOf,
  type Move,
  type Part,
  type Plan,
  type Problem,
  type Repair,
  type Story,
  type Turn,
} from "../api";
import { to } from "../routes";
import { useShelf } from "../shelf";
import { IconButton, Icon } from "../ui/icons";
import { Notice } from "../ui/Notice";
import { AskOutside } from "./Beside";
import { ChatDetails, ChatModel, ModelDialog } from "./ChatDetails";
import { Composer } from "./Composer";
import { FlagReply } from "./FlagReply";
import { Lookup } from "./Lookup";
import { MemoryDialog } from "./Memory";
import { nameFinder } from "./names";
import { GrowingProse, Names, Prose } from "./Prose";
import { Branches, StorySettingsDialog } from "./StoryTools";
import { useSmoothText } from "./useSmoothText";
import { turnsBefore, useStory, type Live } from "./useStory";

export function StoryPage({ id }: { id: string }) {
  const page = useStory(id);
  const settings = useShelf().settings;
  const spoilers = settings?.spoilers ?? false;
  const { story, live, blocked, notice, busy } = page;
  const [restored, setRestored] = useState<{ text: string } | null>(null);
  const [open, setOpen] = useState<"details" | "settings" | "model" | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  /** The memory is open, at one card or at everything. */
  const [remembered, setRemembered] = useState<{ card: string | null } | null>(null);
  const known = story?.names;
  const names = useMemo(
    () =>
      known?.length
        ? { find: nameFinder(known), open: (card: string) => setRemembered({ card }) }
        : null,
    [known],
  );
  const [lastReturned, setLastReturned] = useState(page.returned);
  if (page.returned !== lastReturned) {
    setLastReturned(page.returned);
    if (page.returned) setRestored(page.returned);
  }
  const main = useRef<HTMLElement>(null);
  const last = useRef<HTMLElement>(null);
  const opened = useRef(false);

  const title = story?.title;
  useEffect(() => {
    document.title = title ?? "Chat";
  }, [title]);

  // Bring a new turn to the top once, then leave the page still while it fills in.
  const liveMove = live?.move.id;
  const ready = story !== null;
  const { jumps } = page;
  const jumped = useRef(jumps);
  useLayoutEffect(() => {
    if (!ready) return;
    const first = !opened.current;
    opened.current = true;
    const jump = jumped.current !== jumps;
    jumped.current = jumps;
    if (!first && !jump && liveMove === undefined) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    last.current?.scrollIntoView({
      block: "start",
      behavior: first || jump || calm ? "instant" : "smooth",
    });
  }, [ready, liveMove, jumps]);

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
  const unsettled = live?.move ?? failed;
  const turns = turnsBefore(story.turns, unsettled?.replaces ?? null);
  const lastIndex = unsettled ? -1 : turns.length - 1;
  const writing = live !== null && !live.saved;
  const settled = !writing && !failed && !busy;
  const remembers = settings?.models.find((one) => one.id === story.model)?.memory ?? true;
  const jump = (go: () => Promise<boolean>) => {
    setEditing(null);
    void go();
  };

  return (
    <Shell
      title={story.title}
      page={main}
      tools={
        <>
          <Branches
            story={story}
            busy={!settled}
            onOpen={(branch) => {
              setEditing(null);
              return page.openBranch(branch);
            }}
            onRename={page.renameBranch}
          />
          <IconButton
            icon="undo"
            label={story.undo === "settings" ? "Undo the settings change" : "Undo the last turn"}
            disabled={!settled || !story.undo}
            onClick={() => jump(() => page.undo(story.undo ?? "turn"))}
          />
          <IconButton
            icon="redo"
            label={story.redo === "settings" ? "Redo the settings change" : "Redo the next turn"}
            disabled={!settled || !story.redo}
            onClick={() => jump(() => page.redo(story.redo ?? "turn"))}
          />
          <IconButton
            icon="adjust"
            label="Story settings"
            disabled={!settled}
            onClick={() => setOpen("settings")}
          />
          <IconButton
            icon="memory"
            label="What the story remembers"
            onClick={() => setRemembered({ card: null })}
          />
          <IconButton icon="more" label="Chat details" onClick={() => setOpen("details")} />
        </>
      }
    >
      <Names value={names}>
      <div className="turns">
        {turns.map((turn, index) => (
          <SavedTurn
            key={turn.id}
            storyId={id}
            turn={turn}
            spoilers={spoilers}
            last={index === lastIndex ? last : undefined}
            editing={editing === turn.id && settled}
            onEdit={settled ? () => setEditing(turn.id) : undefined}
            onCancel={() => setEditing(null)}
            onFlag={page.flagged}
            branches={index < turns.length - 1 || live !== null || story.redo === "turn"}
            onRewrite={async (text) => {
              if (await page.again(turn.id, { text })) setEditing(null);
            }}
          >
            {index === lastIndex && editing === null && (
              <NewestTools
                key={turn.id}
                story={story}
                turn={turn}
                busy={!settled}
                onVersion={(id) => void page.chooseVersion(id)}
                onAgain={(note) => void page.again(turn.id, { note })}
                onContinue={() => void page.continue()}
              />
            )}
            {index === lastIndex && remembers && story.unrecorded > 0 && turns.length > 1 && (
              <button
                type="button"
                className="link meta"
                disabled={!settled}
                onClick={() => setRemembered({ card: null })}
              >
                {story.unrecorded === 1
                  ? "This turn isn’t recorded yet. Check again"
                  : `${story.unrecorded} turns aren’t recorded yet`}
              </button>
            )}
          </SavedTurn>
        ))}
        {live && (
          <article className="turn latest" ref={last}>
            <PlayerMove parts={live.move.parts} />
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
            <PlayerMove parts={failed.parts} />
            <FailedReply
              move={failed}
              busy={busy}
              onRetry={() => void page.retry(failed)}
              onAnyway={(how) => void page.sendAnyway(failed, how)}
              onModel={() => setOpen("model")}
              onChange={async () => {
                if (!(await page.discard(failed))) return;
                if (failed.replaces === null) setRestored({ text: failed.input });
                else setEditing(failed.replaces);
              }}
              onKeep={() => void page.discard(failed)}
            />
          </article>
        )}
      </div>
      </Names>
      <footer className="dock">
        {page.said && (
          <div className="said" role="status">
            <p>{page.said.text}</p>
            {page.said.branch && (
              <button
                type="button"
                className="link"
                onClick={() => {
                  const branch = page.said?.branch;
                  if (branch) jump(() => page.openBranch(branch.id));
                }}
              >
                {page.said.branch.label}
              </button>
            )}
            <button type="button" className="link" onClick={page.dismiss}>
              Dismiss
            </button>
          </div>
        )}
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
          written={live?.written ?? false}
          queued={page.queued}
          onUnqueue={page.unqueue}
          waitingFor={
            failed?.problem?.code === "clash"
              ? "Send your last move anyway, or change it, first"
              : failed ? "Try the last move again, or change it, before you send another" : null
          }
          busy={busy}
          onSend={page.send}
          onStop={page.stop}
        >
          <ChatModel model={story.model} onChoose={(model) => void page.change({ model })} />
          <AskOutside
            story={story}
            head={page.head}
            onChanged={(after) => page.changed(after, "The story settings are changed.")}
          />
        </Composer>
      </footer>
      <Lookup storyId={id} page={main} />
      {remembered && (
        <MemoryDialog
          story={story}
          head={page.head}
          spoilers={spoilers}
          card={remembered.card}
          onTurn={(turnId) => {
            setRemembered(null);
            main.current
              ?.querySelector(`[data-turn="${turnId}"]`)
              ?.scrollIntoView({ block: "start", behavior: "instant" });
          }}
          onChanged={(after) => page.changed(after, "The story so far is recorded.")}
          onClose={() => setRemembered(null)}
        />
      )}
      {open === "model" && (
        <ModelDialog
          model={story.model}
          onChoose={(model) => void page.change({ model })}
          onClose={() => setOpen(null)}
        />
      )}
      {open === "settings" && (
        <StorySettingsDialog
          story={story}
          head={page.head}
          onClose={() => setOpen(null)}
          onSaved={(after) => {
            setOpen(null);
            page.changed(after, "The story settings are changed, from the next reply on.");
          }}
        />
      )}
      {open === "details" && (
        <ChatDetails
          story={story}
          turnCount={turns.length - 1 + (live ? 1 : 0)}
          refresh={page.refreshDetails}
          onRenamed={page.renamed}
          onClose={() => setOpen(null)}
        />
      )}
    </Shell>
  );
}

function Shell({
  title,
  tools,
  page,
  children,
}: {
  title?: string;
  tools?: ReactNode;
  page?: Ref<HTMLElement>;
  children: ReactNode;
}) {
  return (
    <main className="main story" ref={page}>
      <header className="story-head">
        <a className="icon-button back" href={to.chats} aria-label="My chats">
          <Icon name="back" />
        </a>
        <h1>{title}</h1>
        <div className="story-tools">{tools}</div>
      </header>
      {children}
    </main>
  );
}

function PlayerMove({ parts, onEdit }: { parts: Part[]; onEdit?: () => void }) {
  if (parts.length === 0) return null; // the story was only asked to go on
  return (
    <div className="move">
      {onEdit && <IconButton icon="edit" label="Edit this move" tip="top" onClick={onEdit} />}
      <p>
        <span className="visually-hidden">Your move: </span>
        {parts.map((part, index) => (
          <span key={index} className={`part-${part.kind}`}>
            {part.text}
          </span>
        ))}
      </p>
    </div>
  );
}

/**
 * Lines that were changed after the reply was written, and what stands there now. Nothing says why,
 * because a reason could give away something that the player's character doesn't know.
 */
function Repairs({ repairs, overruled }: { repairs: Repair[]; overruled: string[] }) {
  if (repairs.length + overruled.length === 0) return null;
  const count = repairs.length + overruled.length;
  return (
    <details className="behind">
      <summary>
        {count === 1 ? "1 line" : `${count} lines`} put right after the reply was written
      </summary>
      <ul>
        {repairs.map((repair, index) => (
          <li key={index}>
            <del>{repair.before}</del> {repair.after ? <ins>{repair.after}</ins> : "(taken out)"}
          </li>
        ))}
        {overruled.map((fact) => (
          <li key={fact}>Still true, whatever the reply says: {fact}</li>
        ))}
      </ul>
    </details>
  );
}

/** Only for players who asked for spoilers. It is loaded when it is opened. */
function PlanBehind({ storyId, turnId }: { storyId: string; turnId: number }) {
  const [plan, setPlan] = useState<Plan | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const load = () => {
    setProblem(null);
    api.plan(storyId, turnId).then(setPlan, (error: unknown) => setProblem(problemOf(error)));
  };
  return (
    <details
      className="behind"
      onToggle={(event) => event.currentTarget.open && plan === null && load()}
    >
      <summary>Plan behind this reply</summary>
      {problem && <Notice problem={problem} />}
      {plan && !plan.thread && <p>This reply was written without a plan.</p>}
      {plan?.thread && (
        <dl>
          <dt>About</dt>
          <dd>{plan.thread}</dd>
          <dt>What changes</dt>
          {plan.changes.map((change) => (
            <dd key={change}>{change}</dd>
          ))}
          {plan.people.length > 0 && <dt>What people want</dt>}
          {plan.people.map((person) => (
            <dd key={person.name}>
              {person.name}: {person.wants}
            </dd>
          ))}
          {plan.explain.length > 0 && <dt>What you need to know</dt>}
          {plan.explain.map((point) => (
            <dd key={point}>{point}</dd>
          ))}
          {plan.new && <dt>New in this scene</dt>}
          {plan.new && <dd>{plan.new}</dd>}
          {plan.open.length > 0 && <dt>Still open</dt>}
          {plan.open.map((matter) => (
            <dd key={matter}>{matter}</dd>
          ))}
        </dl>
      )}
    </details>
  );
}

function SavedTurn({
  storyId,
  turn,
  spoilers,
  last,
  editing,
  branches,
  onEdit,
  onCancel,
  onFlag,
  onRewrite,
  children,
}: {
  storyId: string;
  turn: Turn;
  spoilers: boolean;
  last?: React.RefObject<HTMLElement | null>;
  editing: boolean;
  /** Changing it starts a new branch, because something follows it. */
  branches: boolean;
  onEdit?: () => void;
  onCancel: () => void;
  onFlag: (turnId: number, flag: string | null) => void;
  onRewrite: (text: string) => Promise<void>;
  children: ReactNode;
}) {
  return (
    <article className={last ? "turn latest" : "turn"} ref={last} data-turn={turn.id}>
      {editing ? (
        <EditMove
          text={turn.input ?? ""}
          branches={branches}
          onCancel={onCancel}
          onRewrite={onRewrite}
        />
      ) : (
        <PlayerMove parts={turn.parts} onEdit={onEdit} />
      )}
      {turn.unclosed && !editing && (
        <p className="meta mark-help">
          A mark in this move was opened and never closed. Edit the move if it reads wrong.
        </p>
      )}
      <div className="reply">
        <Prose text={turn.reply} />
      </div>
      {turn.note && <p className="meta note">Your note: {turn.note}</p>}
      <Repairs repairs={turn.repairs} overruled={turn.overruled} />
      {spoilers && turn.move_id !== null && <PlanBehind storyId={storyId} turnId={turn.id} />}
      <div className="reply-foot">
        {children}
        <FlagReply storyId={storyId} turnId={turn.id} flag={turn.flag} onFlag={onFlag} />
      </div>
    </article>
  );
}

function EditMove({
  text,
  branches,
  onCancel,
  onRewrite,
}: {
  text: string;
  branches: boolean;
  onCancel: () => void;
  onRewrite: (text: string) => Promise<void>;
}) {
  const [now, setNow] = useState(text);
  return (
    <form
      className="edit-move"
      onSubmit={(event) => {
        event.preventDefault();
        void onRewrite(now);
      }}
    >
      <textarea
        className="field"
        aria-label="Your move, edited"
        autoFocus
        rows={Math.min(8, Math.max(2, Math.ceil(text.length / 60)))}
        maxLength={20000}
        value={now}
        onChange={(event) => setNow(event.target.value)}
        onKeyDown={(event) => event.key === "Escape" && onCancel()}
      />
      <p className="meta">
        {branches
          ? "The story goes on from here in a new branch. The original stays as it is."
          : "This writes a new version of the reply. The one you have is kept."}
      </p>
      <div className="dialog-actions">
        <button type="button" className="button quiet" onClick={onCancel}>
          Cancel
        </button>
        <button type="submit" className="button" disabled={!now.trim()}>
          Write from here
        </button>
      </div>
    </form>
  );
}

/** What can be done with the newest reply. */
function NewestTools({
  story,
  turn,
  busy,
  onVersion,
  onAgain,
  onContinue,
}: {
  story: Story;
  turn: Turn;
  busy: boolean;
  onVersion: (id: number) => void;
  onAgain: (note: string) => void;
  onContinue: () => void;
}) {
  const [note, setNote] = useState<string | null>(null);
  const { versions } = story;
  const at = versions.indexOf(turn.id);
  if (note !== null)
    return (
      <form
        className="note-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (note.trim()) onAgain(note);
        }}
      >
        <input
          className="field"
          aria-label="What should be different?"
          placeholder="What should be different?"
          autoFocus
          maxLength={2000}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          onKeyDown={(event) => event.key === "Escape" && setNote(null)}
        />
        <button type="submit" className="button" disabled={busy || !note.trim()}>
          New reply
        </button>
        <button type="button" className="button quiet" onClick={() => setNote(null)}>
          Cancel
        </button>
      </form>
    );
  return (
    <div className="turn-tools">
      {versions.length > 1 && (
        <div className="versions" role="group" aria-label="Versions of this reply">
          <IconButton
            icon="previous"
            label="Earlier version"
            tip="top"
            disabled={busy || at <= 0}
            onClick={() => onVersion(versions[at - 1]!)}
          />
          <span aria-live="polite">
            <span className="visually-hidden">Version </span>
            {at + 1} of {versions.length}
          </span>
          <IconButton
            icon="next"
            label="Later version"
            tip="top"
            disabled={busy || at >= versions.length - 1}
            onClick={() => onVersion(versions[at + 1]!)}
          />
        </div>
      )}
      {turn.move_id !== null && (
        <>
          <button type="button" className="chip" disabled={busy} onClick={() => onAgain("")}>
            <Icon name="again" />
            New reply
          </button>
          <button type="button" className="chip" disabled={busy} onClick={() => setNote("")}>
            <Icon name="edit" />
            With a note
          </button>
        </>
      )}
      <button type="button" className="chip" disabled={busy} onClick={onContinue}>
        <Icon name="next" />
        Continue
      </button>
    </div>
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
      {live.connected && live.written && !live.saved && (
        <p className="status checking" role="status">
          Checking…
        </p>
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

/** The move goes against something that the player's character knows. The player decides. */
function Clash({
  move,
  busy,
  onAnyway,
  onChange,
  onKeep,
}: {
  move: Move;
  busy: boolean;
  onAnyway: (how: string) => void;
  onChange: () => void;
  onKeep: () => void;
}) {
  const [how, setHow] = useState("");
  return (
    <div className="reply">
      <ul className="clashes">
        {move.clashes.map((clash, index) => (
          <li key={index}>
            You wrote: {clash.move}
            <br />
            Recorded: {clash.fact}
          </li>
        ))}
      </ul>
      {move.asks_how && (
        <input
          className="field"
          aria-label="How does it fit?"
          placeholder="How does it fit? You can leave this empty."
          maxLength={2000}
          value={how}
          onChange={(event) => setHow(event.target.value)}
        />
      )}
      <Notice problem={move.problem!}>
        <button type="button" className="button" disabled={busy} onClick={() => onAnyway(how)}>
          Send it anyway
        </button>
        <button type="button" className="link" disabled={busy} onClick={onChange}>
          Change my move
        </button>
        {move.replaces !== null && (
          <button type="button" className="link" disabled={busy} onClick={onKeep}>
            Keep the original
          </button>
        )}
      </Notice>
    </div>
  );
}

function FailedReply({
  move,
  busy,
  onRetry,
  onAnyway,
  onModel,
  onChange,
  onKeep,
}: {
  move: Move;
  busy: boolean;
  onRetry: () => void;
  onAnyway: (how: string) => void;
  onModel: () => void;
  onChange: () => void;
  onKeep: () => void;
}) {
  if (!move.problem) return null;
  const said = move.kind === "say" && move.input !== "";
  if (move.problem.code === "clash")
    return <Clash move={move} busy={busy} onAnyway={onAnyway} onChange={onChange} onKeep={onKeep} />;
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
        {move.problem.code === "refused" && (
          <button type="button" className="button quiet" disabled={busy} onClick={onModel}>
            Choose another model
          </button>
        )}
        {said && (
          <button type="button" className="link" disabled={busy} onClick={onChange}>
            Change my move
          </button>
        )}
        {(move.replaces !== null || !said) && (
          <button type="button" className="link" disabled={busy} onClick={onKeep}>
            {move.replaces !== null ? "Keep the original" : "Never mind"}
          </button>
        )}
      </Notice>
    </div>
  );
}
