import { useEffect, useRef, useState, type ReactNode } from "react";

import { IconButton } from "../ui/icons";
import { WriteMyPart } from "./Beside";

interface Props {
  storyId: string;
  /** Text to put back in the box, such as a move being changed. */
  restored: { text: string } | null;
  writing: boolean;
  /** Something else has to be settled before a new move, and this says what. */
  waitingFor: string | null;
  onSend: (text: string) => Promise<boolean>;
  onStop: () => void;
  /** Sits below the text, before Send. */
  children: ReactNode;
}

const touch = () => window.matchMedia("(pointer: coarse)").matches;

export function Composer(props: Props) {
  const { storyId, restored, writing, waitingFor, onSend, onStop, children } = props;
  const key = `draft:${storyId}`;
  const [text, setText] = useState(() => localStorage.getItem(key) ?? "");
  const [lastRestored, setLastRestored] = useState(restored);
  const [sending, setSending] = useState(false);
  /** What was typed before a draft took its place. */
  const [mine, setMine] = useState<string | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);

  if (restored !== lastRestored) {
    setLastRestored(restored);
    // Keep anything already typed below the move that is coming back.
    if (restored) setText(text.trim() ? `${restored.text}\n\n${text}` : restored.text);
  }

  useEffect(() => {
    if (text) localStorage.setItem(key, text);
    else localStorage.removeItem(key);
    const element = box.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${element.scrollHeight}px`;
  }, [key, text]);

  useEffect(() => {
    if (!touch()) box.current?.focus({ preventScroll: true });
  }, [restored]);

  const ready = text.trim() !== "" && !writing && !waitingFor && !sending;

  async function send() {
    if (!ready) return;
    setSending(true);
    // The text stays in the box until the server has saved it.
    if (await onSend(text)) {
      setText((now) => (now === text ? "" : now));
      setMine(null);
    }
    setSending(false);
    if (!touch()) box.current?.focus({ preventScroll: true });
  }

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
      {mine !== null && (
        <button
          type="button"
          className="link put-back"
          onClick={() => {
            setText(mine);
            setMine(null);
          }}
        >
          Put my own text back
        </button>
      )}
      <div className="composer-tools">
        {children}
        {!writing && !waitingFor && (
          <WriteMyPart
            storyId={storyId}
            text={text}
            onChoose={(draft) => {
              setMine(text.trim() ? text : null);
              setText(draft);
              box.current?.focus({ preventScroll: true });
            }}
          />
        )}
        {writing ? (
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
    </form>
  );
}
