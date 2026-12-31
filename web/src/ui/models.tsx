import type { Settings } from "../api";

/** The list of models, used for one chat and for the default. */
export function ModelChoice({
  settings,
  chosen,
  onChoose,
}: {
  settings: Settings;
  chosen: string;
  onChoose: (id: string) => void;
}) {
  return (
    <fieldset>
      <legend className="visually-hidden">Model</legend>
      {settings.models.map((model) => (
        <label key={model.id} className="choice">
          <input
            type="radio"
            name="model"
            checked={model.id === chosen}
            onChange={() => onChoose(model.id)}
          />
          <span>
            <strong>{model.label}</strong>
            <span>{model.about}</span>
          </span>
        </label>
      ))}
    </fieldset>
  );
}

export function KeyHelp({ settings, onCheck }: { settings: Settings; onCheck: () => void }) {
  if (settings.key_status === "ready") return <p>Your OpenRouter key is set.</p>;
  return (
    <div className="key-help">
      <p>
        {settings.key_status === "missing"
          ? "The paid models need an OpenRouter key. Paste it into this file and save:"
          : "The key file has a mistake in it. Check that the key sits between two straight quotes:"}
      </p>
      <code>{settings.key_file}</code>
      <button type="button" className="link" onClick={onCheck}>
        Check again
      </button>
    </div>
  );
}
