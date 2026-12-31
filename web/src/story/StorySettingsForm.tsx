import { useId, useState } from "react";

import type { Choice, Label, Options, StorySettings } from "../api";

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
      <CharacterForm value={value} set={set} />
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
  ["personality", "Personality", "For example, brave until somebody shouts."],
  ["goals", "Goals", "What they want, now and in the long run."],
  ["background", "Background", "Where they come from, and what they know how to do."],
  ["speech", "Way of speaking", "For example, short sentences and bad jokes."],
] as const;

/** Who the player's character is. Short moves lean on it, and so does the writing help. */
export function CharacterForm({
  value,
  set,
}: {
  value: StorySettings;
  set: (part: Partial<StorySettings>) => void;
}) {
  return (
    <fieldset className="form-part character">
      <legend>Your character</legend>
      <p className="meta">
        Fill in as much or as little as you like. It helps the narrator most when your move is
        short. The people in the story don’t know any of it by themselves.
      </p>
      {ABOUT_THE_CHARACTER.map(([part, title, about]) => (
        <LongText
          key={part}
          title={title}
          about={about}
          value={value.character[part]}
          onChange={(text) => set({ character: { ...value.character, [part]: text } })}
        />
      ))}
    </fieldset>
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
        about="Smaller things you want in the story."
        noun="tag"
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
        title="Notes for the narrator"
        about="Anything else you want, in your own words."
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
  onChange,
}: {
  title: string;
  about: string;
  value: string;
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
        rows={3}
        maxLength={1500}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  );
}

const same = (one: string, two: string) => one.toLowerCase() === two.toLowerCase();

/** Genres or tags, each with a meaning that the narrator receives and the player can change. */
function LabelPicker({
  title,
  about,
  noun,
  single = false,
  chosen,
  offered,
  onChange,
}: {
  title: string;
  about: string;
  noun: string;
  /** Only one at a time, so a new one takes the old one's place. */
  single?: boolean;
  chosen: Label[];
  offered: Label[];
  onChange: (labels: Label[]) => void;
}) {
  const id = useId();
  const [name, setName] = useState("");
  const left = offered.filter((one) => !chosen.some((label) => same(label.name, one.name)));

  function add() {
    const wanted = name.trim().replace(/\s+/g, " ");
    setName("");
    if (!wanted || chosen.some((label) => same(label.name, wanted))) return;
    const label = offered.find((one) => same(one.name, wanted)) ?? {
      name: wanted,
      meaning: "",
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
                <textarea
                  rows={1}
                  aria-label={`What ${label.name} means here`}
                  placeholder="What it means, for the narrator"
                  maxLength={400}
                  value={label.meaning}
                  onChange={(event) =>
                    onChange(
                      chosen.map((one) =>
                        one === label ? { ...one, meaning: event.target.value } : one,
                      ),
                    )
                  }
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
            <option key={one.name} value={one.name} />
          ))}
        </datalist>
        <button type="button" className="button quiet" disabled={!name.trim()} onClick={add}>
          {single && chosen.length > 0 ? "Change" : "Add"}
        </button>
      </div>
    </fieldset>
  );
}
