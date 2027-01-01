import { useState } from "react";

import { api, problemOf, type Problem } from "../api";
import { IconButton } from "../ui/icons";
import { Notice } from "../ui/Notice";

/** Marks a reply as one that went wrong. The note can be added, and nothing has to be. */
export function FlagReply({
  storyId,
  turnId,
  flag,
  onFlag,
}: {
  storyId: string;
  turnId: number;
  /** The note, or null if the reply isn't flagged. */
  flag: string | null;
  onFlag: (turnId: number, flag: string | null) => void;
}) {
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  async function save(next: string | null): Promise<boolean> {
    setBusy(true);
    setProblem(null);
    try {
      if (next === null) await api.unflag(storyId, turnId);
      else await api.flag(storyId, turnId, next);
      onFlag(turnId, next);
      return true;
    } catch (error) {
      setProblem(problemOf(error));
      return false;
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <IconButton
        icon="flag"
        label={flag === null ? "Flag this reply" : "Flagged. Change or remove"}
        tip="right"
        className={flag === null ? "flag" : "flag is-flagged"}
        aria-expanded={note !== null}
        disabled={busy}
        onClick={async () => {
          if (note !== null) setNote(null);
          // One press is enough. The note is a second thought.
          else if (flag !== null || (await save(""))) setNote(flag ?? "");
        }}
      />
      {note !== null && (
        <form
          className="note-form flag-form"
          onSubmit={async (event) => {
            event.preventDefault();
            if (await save(note.trim())) setNote(null);
          }}
        >
          <input
            className="field"
            aria-label="What is wrong with this reply?"
            placeholder="Flagged. What is wrong with it, if you like to say?"
            autoFocus
            maxLength={2000}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            onKeyDown={(event) => event.key === "Escape" && setNote(null)}
          />
          <button type="submit" className="button" disabled={busy}>
            {note.trim() ? "Save note" : "Done"}
          </button>
          <button
            type="button"
            className="button quiet"
            disabled={busy}
            onClick={async () => {
              if (await save(null)) setNote(null);
            }}
          >
            Remove flag
          </button>
        </form>
      )}
      {problem && <Notice problem={problem} />}
    </>
  );
}
