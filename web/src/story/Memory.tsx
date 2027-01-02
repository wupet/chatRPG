import { useEffect, useState } from "react";

import {
  api,
  problemOf,
  type Card,
  type Fact,
  type Memory,
  type Problem,
  type Story,
  type Unknown,
} from "../api";
import { Dialog } from "../ui/Dialog";
import { Notice } from "../ui/Notice";

interface Props {
  story: Story;
  head: number;
  spoilers: boolean;
  /** The card to open first, or null for everything. */
  card: string | null;
  onTurn: (turnId: number) => void;
  onChanged: (story: Story) => void;
  onClose: () => void;
}

const GROUPS: [Card["kind"], string][] = [
  ["person", "People"],
  ["place", "Places"],
  ["item", "Things"],
];

const turnName = (turn: number) => (turn === 0 ? "the opening" : `turn ${turn}`);

/** What the story has recorded, as far as the player's character knows. */
export function MemoryDialog(props: Props) {
  const { story, card: first, head, spoilers, onTurn, onChanged, onClose } = props;
  const [memory, setMemory] = useState<Memory | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [open, setOpen] = useState(first);
  useEffect(() => {
    let current = true;
    api.memory(story.id).then(
      (found) => current && setMemory(found),
      (error: unknown) => current && setProblem(problemOf(error)),
    );
    return () => {
      current = false;
    };
  }, [story.id, head]);

  const card = open === null ? undefined : memory?.cards.find((one) => one.id === open);
  const you = memory?.cards.find((one) => one.kind === "you");
  const list = (facts: Fact[]) => <Facts facts={facts} onTurn={onTurn} />;
  const title = card ? (card.kind === "you" ? "You" : card.name) : "What the story remembers";
  return (
    <Dialog title={title} shape="side" onClose={onClose}>
      {problem && <Notice problem={problem} />}
      {!memory && !problem && <p className="meta">Opening…</p>}
      {memory && open !== null && !card && (
        <p className="meta">Nothing is recorded about this yet.</p>
      )}
      {memory && card && (
        <div className="memory">
          <Meeting card={card} />
          {card.between_you.length > 0 && (
            <section>
              <h3>Between you</h3>
              {list(card.between_you)}
            </section>
          )}
          {card.facts.length > 0 && (
            <section>
              <h3>Known</h3>
              {list(card.facts)}
            </section>
          )}
          {card.says.length > 0 && (
            <section>
              <h3>Only said</h3>
              {list(card.says)}
            </section>
          )}
        </div>
      )}
      {memory && open === null && (
        <div className="memory">
          <CatchUp memory={memory} story={story} head={head} onChanged={onChanged} />
          {memory.place && <p>You are in or at {memory.place}.</p>}
          {GROUPS.map(([kind, name]) => {
            const cards = memory.cards.filter((one) => one.kind === kind);
            return (
              cards.length > 0 && (
                <section key={kind}>
                  <h3>{name}</h3>
                  <ul className="card-names">
                    {cards.map((one) => (
                      <li key={one.id}>
                        <button type="button" className="link" onClick={() => setOpen(one.id)}>
                          {one.name}
                        </button>
                        {one.here && <span className="meta"> is here</span>}
                      </li>
                    ))}
                  </ul>
                </section>
              )
            );
          })}
          {you && (
            <section>
              <h3>You</h3>
              {list([...you.facts, ...you.says])}
            </section>
          )}
          {memory.facts.length > 0 && (
            <section>
              <h3>Everything else</h3>
              {list(memory.facts)}
            </section>
          )}
          {memory.left_out > 0 && (
            <p className="meta">
              {memory.left_out === 1 ? "1 thing" : `${memory.left_out} things`} about the last scene
              didn’t fit into what the storyteller was given.
            </p>
          )}
          {spoilers && <NotKnown storyId={story.id} />}
        </div>
      )}
      <p className="meta">
        Is something wrong? Say so under “Ask outside the story”, and it can be put right.
      </p>
      <div className="dialog-actions">
        {open !== null && (
          <button type="button" className="button quiet" onClick={() => setOpen(null)}>
            Show everything
          </button>
        )}
        <button type="button" className="button" onClick={onClose}>
          Back to the story
        </button>
      </div>
    </Dialog>
  );
}

function Meeting({ card }: { card: Card }) {
  if (card.kind !== "person") return null;
  if (card.first_met === null) return <p className="meta">You have only heard of them.</p>;
  const last = card.here ? "here now" : `last seen in ${turnName(card.last_met ?? 0)}`;
  return (
    <p className="meta">
      First met in {turnName(card.first_met)}, {last}.
    </p>
  );
}

function Facts({ facts, onTurn }: { facts: Fact[]; onTurn: (turnId: number) => void }) {
  return (
    <ul className="facts">
      {facts.map((fact, index) => (
        <li key={index}>
          {fact.text}{" "}
          <button
            type="button"
            className="link meta"
            title={fact.words || undefined}
            aria-label={`Go to ${turnName(fact.turn)}`}
            onClick={() => onTurn(fact.turn_id)}
          >
            {turnName(fact.turn)}
          </button>
        </li>
      ))}
    </ul>
  );
}

/** About how much, never less than a cent is worth saying. */
const about = (usd: number | null) =>
  usd === null
    ? "The price isn’t known."
    : usd < 0.01
      ? "It costs less than a cent."
      : `It costs about $${usd.toFixed(2)}.`;

function CatchUp({
  memory,
  story,
  head,
  onChanged,
}: {
  memory: Memory;
  story: Story;
  head: number;
  onChanged: (story: Story) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const turns = memory.unrecorded;
  if (turns === 0) return null;
  const seconds = memory.record_seconds;
  const time = seconds < 90 ? `${seconds} seconds` : `${Math.round(seconds / 60)} minutes`;
  return (
    <div className="suggestion">
      <p>
        {turns === 1 ? "1 turn isn’t" : `${turns} turns aren’t`} recorded yet.{" "}
        {about(memory.record_cost_usd)} It takes about {time}.
      </p>
      {problem && <Notice problem={problem} />}
      <button
        type="button"
        className="button"
        disabled={busy}
        onClick={() => {
          setBusy(true);
          setProblem(null);
          api
            .recordSoFar(story.id, head)
            .then(onChanged, (error: unknown) => setProblem(problemOf(error)))
            .finally(() => setBusy(false));
        }}
      >
        {busy ? "Reading the story…" : "Record the story so far"}
      </button>
    </div>
  );
}

/** Only for players who asked for spoilers. It is loaded when it is opened. */
function NotKnown({ storyId }: { storyId: string }) {
  const [found, setFound] = useState<Unknown[] | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const load = () => {
    setProblem(null);
    api.unknown(storyId).then(setFound, (error: unknown) => setProblem(problemOf(error)));
  };
  return (
    <details
      className="behind"
      onToggle={(event) => event.currentTarget.open && found === null && load()}
    >
      <summary>What your character doesn’t know</summary>
      {problem && <Notice problem={problem} />}
      {found?.length === 0 && <p>Nothing that is recorded.</p>}
      <ul>
        {found?.map((one, index) => (
          <li key={index}>
            {one.text}
            {one.known_by.length > 0 && (
              <span className="meta"> Known to {one.known_by.join(", ")}.</span>
            )}
          </li>
        ))}
      </ul>
    </details>
  );
}
