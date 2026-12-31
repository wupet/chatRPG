import { useEffect, useId, useState } from "react";

import { api, problemOf, type Character, type Persona, type Problem } from "../api";
import { Notice } from "../ui/Notice";

export const NOBODY: Character = {
  name: "",
  about: "",
  abilities: "",
  personality: "",
  goals: "",
  background: "",
  speech: "",
};

const alike = (one: Character, two: Character) => JSON.stringify(one) === JSON.stringify(two);

/** Copies a character into a story, from the player's library or the world, or back into it. */
export function StartFrom({
  character,
  offered = [],
  onChange,
}: {
  character: Character;
  /** Characters that the world has ready. */
  offered?: Character[];
  onChange: (character: Character) => void;
}) {
  const id = useId();
  const [mine, setMine] = useState<Persona[]>([]);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.personas().then(setMine, (error: unknown) => setProblem(problemOf(error)));
  }, []);

  const groups = [
    { label: "My characters", from: mine.map((one) => one.character) },
    { label: "Made for this world", from: offered },
  ];
  const all = groups.flatMap((group) => group.from);
  const at = all.findIndex((one) => alike(one, character));
  const saved = mine.some((one) => alike(one.character, character));

  return (
    <div className="form-part">
      <label htmlFor={id}>Start from</label>
      <div className="start-from">
        <select
          id={id}
          className="field"
          value={at >= 0 ? at : alike(character, NOBODY) ? "nobody" : "changed"}
          onChange={(event) => {
            const chosen = event.target.value;
            if (chosen !== "changed") onChange(all[Number(chosen)] ?? NOBODY);
          }}
        >
          <option value="changed" hidden>
            {character.name ? `${character.name}, as written below` : "As written below"}
          </option>
          {groups
            .filter((group) => group.from.length > 0)
            .map((group) => (
              <optgroup key={group.label} label={group.label}>
                {group.from.map((one) => (
                  <option key={all.indexOf(one)} value={all.indexOf(one)}>
                    {one.name}
                  </option>
                ))}
              </optgroup>
            ))}
          <option value="nobody">Somebody new</option>
        </select>
        {character.name.trim() && !saved && (
          <button
            type="button"
            className="link"
            disabled={busy}
            onClick={() => {
              setBusy(true);
              setProblem(null);
              api
                .addPersona(character)
                .then(setMine, (error: unknown) => setProblem(problemOf(error)))
                .finally(() => setBusy(false));
            }}
          >
            Save to my characters
          </button>
        )}
      </div>
      <p className="meta">The story gets its own copy, so changes here stay in this story.</p>
      {problem && <Notice problem={problem} />}
    </div>
  );
}
