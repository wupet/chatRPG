import { useCallback, useEffect, useState } from "react";

import { api, problemOf, type Character, type Persona, type Problem } from "../api";
import { NOBODY } from "../story/StartFrom";
import { CharacterForm } from "../story/StorySettingsForm";
import { Dialog } from "../ui/Dialog";
import { Notice } from "../ui/Notice";
import { Loading, Page, TryAgain } from "./Page";

/** The player's own characters. Stories copy them, so nothing here changes a story. */
export function CharactersPage() {
  const [mine, setMine] = useState<Persona[] | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [editing, setEditing] = useState<Persona | "new" | null>(null);
  const [deleting, setDeleting] = useState<Persona | null>(null);

  const load = useCallback(
    () =>
      api.personas().then(
        (found) => {
          setMine(found);
          setProblem(null);
        },
        (error: unknown) => setProblem(problemOf(error)),
      ),
    [],
  );
  useEffect(() => void load(), [load]);

  function run(task: Promise<Persona[]>) {
    setProblem(null);
    task.then(
      (found) => {
        setMine(found);
        setDeleting(null);
      },
      (error: unknown) => setProblem(problemOf(error)),
    );
  }

  return (
    <Page>
      <header className="page-head">
        <h1>My characters</h1>
        <button type="button" className="button" onClick={() => setEditing("new")}>
          New character
        </button>
      </header>
      <p className="meta">
        Play them in any world. A story gets its own copy, so what happens there never changes the
        character here.
      </p>
      {!mine && problem && <TryAgain problem={problem} onRetry={() => void load()} />}
      {!mine && !problem && <Loading what="Loading your characters" />}
      {mine && problem && <Notice problem={problem} />}
      {mine?.length === 0 && (
        <p>
          You have none yet. Write one here, or save one from a world’s page or a story’s settings.
        </p>
      )}
      {mine && mine.length > 0 && (
        <ul className="personas">
          {mine.map((one) => (
            <li key={one.id}>
              <div>
                <strong>{one.character.name}</strong>
                {one.default && <span className="meta"> Starts new stories</span>}
                <p>{one.character.about || one.character.personality}</p>
              </div>
              <div className="persona-tools">
                <button
                  type="button"
                  className="link"
                  aria-label={`Edit ${one.character.name}`}
                  onClick={() => setEditing(one)}
                >
                  Edit
                </button>
                <button
                  type="button"
                  className="link"
                  aria-label={`Delete ${one.character.name}`}
                  onClick={() => setDeleting(one)}
                >
                  Delete
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {editing && (
        <EditCharacter
          persona={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={(found) => {
            setMine(found);
            setEditing(null);
          }}
        />
      )}
      {deleting && (
        <Dialog title={`Delete “${deleting.character.name}”?`} onClose={() => setDeleting(null)}>
          <p>Stories you have started with this character keep their own copy.</p>
          <div className="dialog-actions">
            <button type="button" className="button quiet" onClick={() => setDeleting(null)}>
              Keep
            </button>
            <button
              type="button"
              className="button danger"
              onClick={() => run(api.deletePersona(deleting.id))}
            >
              Delete character
            </button>
          </div>
        </Dialog>
      )}
    </Page>
  );
}

function EditCharacter({
  persona,
  onSaved,
  onClose,
}: {
  persona: Persona | null;
  onSaved: (found: Persona[]) => void;
  onClose: () => void;
}) {
  const [value, setValue] = useState<Character>(persona?.character ?? NOBODY);
  const [usual, setUsual] = useState(persona?.default ?? false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Dialog title={persona ? "Edit character" : "New character"} shape="wide" onClose={onClose}>
      <CharacterForm value={value} onChange={setValue} />
      <label className="choice">
        <input
          type="checkbox"
          checked={usual}
          onChange={(event) => setUsual(event.target.checked)}
        />
        <span>
          <strong>Start new stories with this character</strong>
          <span>You can still choose somebody else on a world’s page.</span>
        </span>
      </label>
      {problem && <Notice problem={problem} />}
      <div className="dialog-actions sticky">
        <button type="button" className="button quiet" onClick={onClose}>
          Cancel
        </button>
        <button
          type="button"
          className="button"
          disabled={busy || !value.name.trim()}
          onClick={() => {
            setBusy(true);
            setProblem(null);
            const saving = persona
              ? api.changePersona(persona.id, value, usual)
              : api.addPersona(value, usual);
            saving.then(onSaved, (error: unknown) => {
              setProblem(problemOf(error));
              setBusy(false);
            });
          }}
        >
          Save character
        </button>
      </div>
    </Dialog>
  );
}
