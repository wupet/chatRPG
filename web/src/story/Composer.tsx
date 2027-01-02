import { useEffect, useRef, useState, type ReactNode } from "react";

import { api, problemOf, type Problem } from "../api";
import { Icon, IconButton } from "../ui/icons";
import { Notice } from "../ui/Notice";
import { Ideas, MOST_EARLIER } from "./Beside";
import { onDeleted, readDraft, saveDraft } from "./drafts";

interface Props {
  storyId: string;
  /** Text to put back in the box, such as a move being changed. */
  restored: { text: string } | null;
  writing: boolean;
  /** Every word of the reply is there. A move sent now waits until the reply is saved. */
  written: boolean;
  /** The move that is waiting. */
  queued: string | null;
  onUnqueue: () => void;
  /** Something else has to be settled before a new move, and this says what. */
  waitingFor: string | null;
  /** Another change, such as an undo, is on its way. A move sent now would miss it. */
  busy: boolean;
  onSend: (text: string) => Promise<boolean>;
  onStop: () => void;
  /** Sits below the text, before Send. */
  children: ReactNode;
}

/** What the writing help did to the text in the box. */
interface Helped {
  original: string;
  /** Every version so far, so that another try is different. The last one is in the box. */
  tries: string[];
  /** What to go back to after the original, if the help was used on helped text. */
  before: Helped | null;
}

const touch = () => window.matchMedia("(pointer: coarse)").matches;

export function Composer(props: Props) {
  const { storyId, restored, writing, waitingFor, busy, onSend, onStop, children } = props;
  const { written, queued, onUnqueue } = props;
  const [text, setText] = useState(() => readDraft(storyId));
  const [lastRestored, setLastRestored] = useState(restored);
  const [sending, setSending] = useState(false);
  const [helped, setHelped] = useState<Helped | null>(null);
  const [helping, setHelping] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [choosing, setChoosing] = useState(false);
  /** Set once the chat is deleted in another tab. From then on, nothing typed here is kept. */
  const deleted = useRef(false);
  /** Counts the requests for help, so that a cancelled one can't change the text. */
  const request = useRef(0);
  const box = useRef<HTMLTextAreaElement>(null);

  if (restored !== lastRestored) {
    setLastRestored(restored);
    // Keep anything already typed below the move that is coming back.
    if (restored) setText(text.trim() ? `${restored.text}\n\n${text}` : restored.text);
  }

  useEffect(() => {
    saveDraft(storyId, deleted.current ? "" : text);
    const element = box.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${element.scrollHeight}px`;
  }, [storyId, text]);

  useEffect(
    () =>
      onDeleted(storyId, () => {
        deleted.current = true;
        request.current++; // help that is still on its way must not fill the box again
        saveDraft(storyId, "");
        setText("");
        setHelped(null);
        setHelping(false);
      }),
    [storyId],
  );

  useEffect(() => {
    if (!touch()) box.current?.focus({ preventScroll: true });
  }, [restored]);

  const open = !writing || (written && queued === null);
  const ready = text.trim() !== "" && open && !waitingFor && !busy && !sending && !helping;

  async function send() {
    if (!ready) return;
    setSending(true);
    // The text stays in the box until the server has saved it.
    if (await onSend(text)) {
      setText((now) => (now === text ? "" : now));
      setHelped(null);
      setProblem(null);
    }
    setSending(false);
    if (!touch()) box.current?.focus({ preventScroll: true });
  }

  /** Writes the text out more fully, in its place. It is never sent by itself. */
  async function fleshOut(original: string, earlier: string[], before: Helped | null) {
    const mine = ++request.current;
    setHelping(true);
    setProblem(null);
    try {
      const [fuller] = (await api.drafts(storyId, original, earlier)).drafts;
      if (mine !== request.current || fuller === undefined) return;
      setText(fuller);
      setHelped({ original, tries: [...earlier, fuller].slice(-MOST_EARLIER), before });
    } catch (error) {
      if (mine === request.current) setProblem(problemOf(error));
    } finally {
      if (mine === request.current) {
        setHelping(false);
        if (!touch()) box.current?.focus({ preventScroll: true });
      }
    }
  }

  const untouched = helped !== null && text === helped.tries.at(-1);

  return (
    <form
      className="composer"
      onSubmit={(event) => {
        event.preventDefault();
        void send();
      }}
    >
      <textarea
        ref={box}
        rows={1}
        value={text}
        maxLength={20000}
        aria-label="Your move"
        readOnly={helping}
        aria-busy={helping}
        placeholder={waitingFor ?? "What do you do?"}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          const plainEnter = event.key === "Enter" && !event.shiftKey;
          if (plainEnter && !event.nativeEvent.isComposing && !touch()) {
            event.preventDefault();
            void send();
          }
        }}
      />
      {problem && (
        <Notice problem={problem}>
          <button type="button" className="link" onClick={() => setProblem(null)}>
            Dismiss
          </button>
        </Notice>
      )}
      {queued !== null && (
        <div className="helped queued" role="status">
          <span className="meta">Sent as soon as this reply is finished: {queued}</span>
          <button type="button" className="link" onClick={onUnqueue}>
            Take it back
          </button>
        </div>
      )}
      {(helping || helped) && (
        <div className="helped" role="status">
          {helping ? (
            <>
              <span className="meta">Writing it out more fully…</span>
              <button
                type="button"
                className="link"
                onClick={() => {
                  request.current++;
                  setHelping(false);
                }}
              >
                Cancel
              </button>
            </>
          ) : (
            helped && (
              <>
                <button
                  type="button"
                  className="link"
                  onClick={() => {
                    setText(helped.original);
                    setHelped(helped.before);
                  }}
                >
                  Put my own text back
                </button>
                {untouched && !writing && !waitingFor && (
                  <button
                    type="button"
                    className="link"
                    onClick={() => void fleshOut(helped.original, helped.tries, helped.before)}
                  >
                    Try again
                  </button>
                )}
              </>
            )
          )}
        </div>
      )}
      <div className="composer-tools">
        {children}
        {!writing && !waitingFor && (
          <button
            type="button"
            className="chip"
            aria-label="Help me write"
            disabled={helping}
            onClick={() => {
              if (text.trim()) void fleshOut(text, [], helped);
              else setChoosing(true);
            }}
          >
            <Icon name="quill" />
            <span className="long">Help me write</span>
            <span className="short" aria-hidden="true">
              Help
            </span>
          </button>
        )}
        {writing && !(written && queued === null && text.trim()) ? (
          <IconButton
            key="stop"
            icon="stop"
            label="Stop"
            tip="top"
            className="send"
            onClick={onStop}
          />
        ) : (
          <IconButton
            key="send"
            type="submit"
            icon="up"
            label="Send"
            tip="top"
            className="send"
            disabled={!ready}
          />
        )}
      </div>
      {choosing && (
        <Ideas
          storyId={storyId}
          onClose={() => setChoosing(false)}
          onChoose={(idea) => {
            setChoosing(false);
            setHelped(null);
            setText(idea);
            box.current?.focus({ preventScroll: true });
          }}
        />
      )}
    </form>
  );
}
