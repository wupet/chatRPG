import { useId, useState } from "react";

import type { Character, Choice, Label, Options, StorySettings } from "../api";
import { StartFrom } from "./StartFrom";

interface FormProps {
  value: StorySettings;
  /** What this world asks. */
  choices: Choice[];
  options: Options;
  onChange: (value: StorySettings) => void;
}

/** Everything about how a story is told. Used before it starts and at any time after. */
export function StorySettingsForm({ value, choices, options, onChange }: FormProps) {
  const set = (part: Partial<StorySettings>) => onChange({ ...value, ...part });
  return (
    <>
      <WorldChoices value={value} choices={choices} onChange={onChange} />
      <fieldset className="form-part character">
        <legend>Your character</legend>
        <p className="meta">
          Fill in as much or as little as you like. The narrator always knows it. The people in the
          story only know what they have seen or been told.
        </p>
        <StartFrom character={value.character} onChange={(character) => set({ character })} />
        <CharacterForm value={value.character} onChange={(character) => set({ character })} />
      </fieldset>
      <WritingForm value={value} options={options} set={set} />
    </>
  );
}

export function WorldChoices({
  value,
  choices,
  onChange,
}: Pick<FormProps, "value" | "choices" | "onChange">) {
  return choices.map((choice) => (
    <OneOf
      key={choice.id}
      choice={choice}
      value={value.choices[choice.id] ?? ""}
      onChange={(id) => onChange({ ...value, choices: { ...value.choices, [choice.id]: id } })}
    />
  ));
}

const ABOUT_THE_CHARACTER = [
  [
    "about",
    "Who they are",
    "For example, their age, their work, what they look like, and “she” or “he”.",
  ],
  [
    "abilities",
    "What they can do",
    "Skills, powers and anything else they are good at, or very bad at.",
  ],
  ["personality", "Personality", "For example, brave until somebody shouts."],
  ["goals", "Goals", "What they want, now and in the long run."],
  ["background", "Background", "Where they come from, and whom they know."],
  ["speech", "Way of speaking", "For example, short sentences and bad jokes."],
] as const;

/** One of the player's characters, in the library or as a story's own copy. */
export function CharacterForm({
  value,
  onChange,
}: {
  value: Character;
  onChange: (value: Character) => void;
}) {
  const id = useId();
  return (
    <>
      <div className="form-part">
        <label htmlFor={id}>Name</label>
        <input
          id={id}
          className="field"
          maxLength={80}
          autoComplete="off"
          value={value.name}
          onChange={(event) => onChange({ ...value, name: event.target.value })}
        />
      </div>
      {ABOUT_THE_CHARACTER.map(([part, title, about]) => (
        <LongText
          key={part}
          title={title}
          about={about}
          value={value[part]}
          onChange={(text) => onChange({ ...value, [part]: text })}
        />
      ))}
    </>
  );
}

export function WritingForm({
  value,
  options,
  set,
}: {
  value: StorySettings;
  options: Options;
  set: (part: Partial<StorySettings>) => void;
}) {
  return (
    <>
      <LabelPicker
        title="Main genre"
        about="Sets the overall feel. It nudges the story and is never a rule."
        noun="genre"
        single
        chosen={value.genre ? [value.genre] : []}
        offered={options.genres}
        onChange={(labels) => set({ genre: labels[0] ?? null })}
      />
      <LabelPicker
        title="More genres"
        about="These add flavor to the main one."
        noun="genre"
        chosen={value.more_genres}
        offered={options.genres}
        onChange={(more_genres) => set({ more_genres })}
      />
      <LabelPicker
        title="Tags"
        about="Anything else that matters: tropes, themes, the setting, the tone, the pacing."
        noun="tag"
        typed
        chosen={value.tags}
        offered={options.tags}
        onChange={(tags) => set({ tags })}
      />
      <LongText
        title="How to blend them"
        about="For example, which one leads, and how far to go."
        value={value.blend}
        onChange={(blend) => set({ blend })}
      />
      {options.choices.map((choice) => (
        <OneOf
          key={choice.id}
          choice={choice}
          value={value[choice.id as "length"]}
          onChange={(id) => set({ [choice.id]: id })}
        />
      ))}
      <LongText
        title="Notes for the storyteller"
        about="These start with the author’s notes. Change them as you like. What you write counts for more than the author’s notes and the tags."
        most={6000}
        value={value.guidance}
        onChange={(guidance) => set({ guidance })}
      />
    </>
  );
}

function OneOf({
  choice,
  value,
  onChange,
}: {
  choice: Choice;
  value: string;
  onChange: (id: string) => void;
}) {
  const name = useId();
  return (
    <fieldset className="form-part">
      <legend>{choice.name}</legend>
      {choice.about && <p className="meta">{choice.about}</p>}
      {choice.options.map((option) => (
        <label key={option.id} className="choice">
          <input
            type="radio"
            name={name}
            checked={option.id === value}
            onChange={() => onChange(option.id)}
          />
          <span>
            <strong>{option.name}</strong>
            <span>{option.about}</span>
          </span>
        </label>
      ))}
    </fieldset>
  );
}

function LongText({
  title,
  about,
  value,
  most = 1500,
  onChange,
}: {
  title: string;
  about: string;
  value: string;
  most?: number;
  onChange: (value: string) => void;
}) {
  const id = useId();
  return (
    <div className="form-part">
      <label htmlFor={id}>{title}</label>
      <p className="meta" id={`${id}-about`}>
        {about}
      </p>
      <textarea
        id={id}
        className="field"
        aria-describedby={`${id}-about`}
        rows={Math.min(Math.max(3, value.split("\n").length + 1), 12)}
        maxLength={most}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  );
}

const TYPES = ["trope", "theme", "setting", "tone", "pacing"];
const same = (one: string, two: string) => one.toLowerCase() === two.toLowerCase();

/** Genres or tags, each with a meaning that the narrator receives and the player can change. */
function LabelPicker({
  title,
  about,
  noun,
  single = false,
  typed = false,
  chosen,
  offered,
  onChange,
}: {
  title: string;
  about: string;
  noun: string;
  /** Only one at a time, so a new one takes the old one's place. */
  single?: boolean;
  /** Each one can say what kind it is. */
  typed?: boolean;
  chosen: Label[];
  offered: Label[];
  onChange: (labels: Label[]) => void;
}) {
  const id = useId();
  const [name, setName] = useState("");
  const left = offered.filter((one) => !chosen.some((label) => same(label.name, one.name)));

  const change = (label: Label, part: Partial<Label>) =>
    onChange(chosen.map((one) => (one === label ? { ...one, ...part } : one)));

  function add() {
    const wanted = name.trim().replace(/\s+/g, " ");
    setName("");
    if (!wanted || chosen.some((label) => same(label.name, wanted))) return;
    const label = offered.find((one) => same(one.name, wanted)) ?? {
      name: wanted,
      meaning: "",
      type: "",
    };
    onChange(single ? [label] : [...chosen, label]);
  }

  return (
    <fieldset className="form-part">
      <legend>{title}</legend>
      <p className="meta">{about}</p>
      {chosen.length > 0 && (
        <ul className="labels">
          {chosen.map((label) => (
            <li key={label.name}>
              <div>
                <strong>{label.name}</strong>
                {typed && (
                  <input
                    className="label-type"
                    list={`${id}-types`}
                    aria-label={`What kind of tag ${label.name} is`}
                    placeholder="Kind, if you like"
                    maxLength={40}
                    value={label.type}
                    onChange={(event) => change(label, { type: event.target.value })}
                  />
                )}
                <textarea
                  rows={1}
                  aria-label={`What ${label.name} means here`}
                  placeholder="What it means, for the narrator"
                  maxLength={400}
                  value={label.meaning}
                  onChange={(event) => change(label, { meaning: event.target.value })}
                />
              </div>
              <button
                type="button"
                className="link"
                aria-label={`Remove ${label.name}`}
                onClick={() => onChange(chosen.filter((one) => one !== label))}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="add-label">
        <input
          className="field"
          list={id}
          value={name}
          maxLength={40}
          aria-label={single && chosen.length > 0 ? `Another main ${noun}` : `Add a ${noun}`}
          placeholder={
            single && chosen.length > 0
              ? "Choose another, or make one up"
              : `Choose a ${noun}, or make one up`
          }
          onChange={(event) => setName(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            add();
          }}
        />
        <datalist id={id}>
          {left.map((one) => (
            <option key={one.name} value={one.name}>
              {one.type}
            </option>
          ))}
        </datalist>
        {typed && (
          <datalist id={`${id}-types`}>
            {[...new Set([...TYPES, ...offered.map((one) => one.type)])]
              .filter(Boolean)
              .map((type) => (
                <option key={type} value={type} />
              ))}
          </datalist>
        )}
        <button type="button" className="button quiet" disabled={!name.trim()} onClick={add}>
          {single && chosen.length > 0 ? "Change" : "Add"}
        </button>
      </div>
    </fieldset>
  );
}
