import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";

import { api, problemOf, type Aside, type Problem, type Story } from "../api";
import { Dialog } from "../ui/Dialog";
import { Icon, IconButton } from "../ui/icons";
import { Notice } from "../ui/Notice";

/** The app accepts no more than this. */
export const MOST_EARLIER = 9;

/** Moves to choose from when the text box is empty. A chosen one goes into the box, unsent. */
export function Ideas({
  storyId,
  onClose,
  onChoose,
}: {
  storyId: string;
  onClose: () => void;
  onChoose: (idea: string) => void;
}) {
  /** Every idea so far, so that the next ones are different. */
  const [seen, setSeen] = useState<string[]>([]);
  const [ideas, setIdeas] = useState<string[] | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  useEffect(() => {
    let current = true;
    api.drafts(storyId, "", seen).then(
      (answer) => current && setIdeas(answer.drafts),
      (error: unknown) => current && setProblem(problemOf(error)),
    );
    return () => {
      current = false;
    };
  }, [storyId, seen]);

  const again = () => {
    setSeen([...seen, ...(ideas ?? [])].slice(-MOST_EARLIER));
    setIdeas(null);
    setProblem(null);
  };
  return (
    <Dialog title="What could I do?" onClose={onClose}>
      <p className="meta">Choose one to put it in the text box. You can change it before you send.</p>
      {problem && <Notice problem={problem} />}
      {!ideas && !problem && <Busy text="Thinking of a few moves" />}
      {ideas && (
        <ul className="drafts">
          {ideas.map((idea, index) => (
            <li key={index}>
              <button type="button" onClick={() => onChoose(idea)}>
                {idea}
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="dialog-actions">
        <button type="button" className="button quiet" onClick={onClose}>
          Close
        </button>
        <button type="button" className="button" disabled={!ideas && !problem} onClick={again}>
          {problem ? "Try again" : "Other ideas"}
        </button>
      </div>
    </Dialog>
  );
}

/** A chat about the story, beside it. Nothing in here reaches the narrator. */
export function AskOutside({
  story,
  head,
  onChanged,
}: {
  story: Story;
  head: number;
  onChanged: (story: Story) => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="chip"
        aria-label="Ask outside the story"
        onClick={() => setOpen(true)}
      >
        <Icon name="aside" />
        <span className="long">Ask outside the story</span>
        <span className="short" aria-hidden="true">
          Ask
        </span>
      </button>
      {open && (
        <AsideDialog
          story={story}
          head={head}
          onChanged={onChanged}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}

function AsideDialog({
  story,
  head,
  onChanged,
  onClose,
}: {
  story: Story;
  head: number;
  onChanged: (story: Story) => void;
  onClose: () => void;
}) {
  const [asides, setAsides] = useState<Aside[] | null>(null);
  const [text, setText] = useState("");
  const [asked, setAsked] = useState<string | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.asides(story.id).then(setAsides, (error: unknown) => setProblem(problemOf(error)));
  }, [story.id]);
  useLayoutEffect(() => {
    // Braces, because newer browsers return a promise here and React would take it for a cleanup.
    void end.current?.scrollIntoView({ block: "end" });
  }, [asides, asked, problem]);

  async function ask() {
    const question = text.trim();
    if (!question || asked !== null) return;
    setAsked(question);
    setText("");
    setProblem(null);
    try {
      setAsides(await api.ask(story.id, question));
    } catch (error) {
      setProblem(problemOf(error));
      setText((now) => now || question); // nothing typed is lost
    }
    setAsked(null);
  }

  async function decide(aside: Aside, accept: boolean) {
    setProblem(null);
    try {
      const after = await api.decide(story.id, aside.id, accept, head);
      if (accept) onChanged(after);
      setAsides(await api.asides(story.id));
    } catch (error) {
      setProblem(problemOf(error));
    }
  }

  return (
    <Dialog title="Outside the story" shape="side" onClose={onClose}>
      <p className="meta">
        Ask what happened, how something works, or how you’d like the story to be. Nobody in the
        story hears this.
      </p>
      <div className="asides" role="log" aria-label="Talk outside the story">
        {asides?.map((aside) => (
          <div key={aside.id} className={`aside ${aside.author}`}>
            <p>{aside.text}</p>
            {aside.changes.length > 0 && (
              <Suggestion aside={aside} onDecide={(accept) => void decide(aside, accept)} />
            )}
          </div>
        ))}
        {asked !== null && (
          <>
            <div className="aside player">
              <p>{asked}</p>
            </div>
            <Busy text="Answering" />
          </>
        )}
        {problem && <Notice problem={problem} />}
        <div ref={end} />
      </div>
      <form
        className="add-label"
        onSubmit={(event) => {
          event.preventDefault();
          void ask();
        }}
      >
        <input
          className="field"
          aria-label="Your question"
          autoFocus
          maxLength={4000}
          placeholder="Ask, or say what you’d like"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <IconButton
          type="submit"
          icon="up"
          label="Ask"
          tip="top"
          className="send"
          disabled={!text.trim() || asked !== null}
        />
      </form>
      <button type="button" className="button quiet" onClick={onClose}>
        Back to the story
      </button>
    </Dialog>
  );
}

function Suggestion({
  aside,
  onDecide,
}: {
  aside: Aside;
  onDecide: (accept: boolean) => void;
}): ReactNode {
  return (
    <div className="suggestion">
      <dl>
        {aside.changes.map((change) => (
          <div key={change.name}>
            <dt>{change.name}</dt>
            <dd>
              <del>{change.before}</del> <ins>{change.after}</ins>
            </dd>
          </div>
        ))}
      </dl>
      {aside.decision ? (
        <p className="meta">{aside.decision === "accepted" ? "Changed" : "Left as it was"}</p>
      ) : (
        <div className="notice-actions">
          <button type="button" className="button" onClick={() => onDecide(true)}>
            Change it
          </button>
          <button type="button" className="link" onClick={() => onDecide(false)}>
            Leave it as it is
          </button>
        </div>
      )}
    </div>
  );
}

function Busy({ text }: { text: string }) {
  return (
    <div className="waiting">
      <i aria-hidden="true" /> <i aria-hidden="true" /> <i aria-hidden="true" />
      <p className="status" role="status">
        {text}
      </p>
    </div>
  );
}
