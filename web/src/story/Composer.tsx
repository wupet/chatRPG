import { useEffect, useRef, useState } from "react";

interface Props {
  storyId: string;
  /** Text to put back in the box, such as a move being changed. */
  restored: { text: string } | null;
  writing: boolean;
  /** Something else has to be settled before a new move, and this says what. */
  waitingFor: string | null;
  onSend: (text: string) => Promise<boolean>;
  onStop: () => void;
}

const touch = () => window.matchMedia("(pointer: coarse)").matches;

export function Composer({ storyId, restored, writing, waitingFor, onSend, onStop }: Props) {
  const key = `draft:${storyId}`;
  const [text, setText] = useState(() => localStorage.getItem(key) ?? "");
  const [lastRestored, setLastRestored] = useState(restored);
  const [sending, setSending] = useState(false);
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
    if (await onSend(text)) setText((now) => (now === text ? "" : now));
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
      <div className="composer-box">
        <textarea
          ref={box}
          rows={1}
          value={text}
          maxLength={20000}
          aria-label="Your move"
          aria-describedby="composer-hint"
          placeholder="What do you do?"
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            const plainEnter = event.key === "Enter" && !event.shiftKey;
            if (plainEnter && !event.nativeEvent.isComposing && !touch()) {
              event.preventDefault();
              void send();
            }
          }}
        />
        {writing ? (
          <button type="button" className="button quiet" onClick={onStop}>
            Stop
          </button>
        ) : (
          <button type="submit" className="button" disabled={!ready}>
            Send
          </button>
        )}
      </div>
      <p id="composer-hint" className="hint">
        {waitingFor ?? "Enter to send, Shift+Enter for a new line"}
      </p>
    </form>
  );
}
