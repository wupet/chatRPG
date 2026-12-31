import { useEffect, useRef, useState } from "react";

import { api, problemOf, type Problem, type Settings, type SettingsChange } from "./api";
import { Notice } from "./Notice";

const dollars = (amount: number) =>
  amount > 0 && amount < 0.01
    ? "under $0.01"
    : amount.toLocaleString("en-US", { style: "currency", currency: "USD" });

export function ModelMenu() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);

  async function update(request: Promise<Settings>) {
    try {
      setSettings(await request);
      setProblem(null);
    } catch (error) {
      setProblem(problemOf(error));
    }
  }

  useEffect(() => {
    let current = true;
    api.settings().then(
      (loaded) => current && setSettings(loaded),
      () => undefined, // the page itself already says when the app can't be reached
    );
    return () => {
      current = false;
    };
  }, []);

  // Show the choice at once, and go back to the old one if it couldn't be saved.
  async function change(what: SettingsChange) {
    const before = settings;
    if (before && what.narrator) setSettings({ ...before, narrator: what.narrator });
    try {
      setSettings(await api.changeSettings(what));
      setProblem(null);
    } catch (error) {
      setSettings(before);
      setProblem(problemOf(error));
    }
  }
  const chosen = settings?.models.find((model) => model.id === settings.narrator);
  const keyNeeded = chosen?.needs_key && settings?.key_status !== "ready";

  return (
    <>
      <button
        type="button"
        className="link"
        onClick={() => {
          dialog.current?.showModal();
          void update(api.settings()); // the key file or the amount spent may have changed
        }}
      >
        {chosen?.label ?? "Model"}
        {keyNeeded && <span className="needs-key">needs a key</span>}
      </button>
      <dialog
        ref={dialog}
        className="menu"
        aria-labelledby="menu-title"
        onClick={(event) => event.target === dialog.current && dialog.current?.close()}
      >
        <div className="menu-body">
          <h2 id="menu-title">Who writes the story</h2>
          {problem && <Notice problem={problem} />}
          {settings && (
            <>
              <fieldset>
                <legend className="visually-hidden">Model</legend>
                {settings.models.map((model) => (
                  <label key={model.id} className="choice">
                    <input
                      type="radio"
                      name="model"
                      checked={model.id === settings.narrator}
                      onChange={() => void change({ narrator: model.id })}
                    />
                    <span>
                      <strong>{model.label}</strong>
                      <span className="choice-about">{model.about}</span>
                    </span>
                  </label>
                ))}
              </fieldset>
              <KeyHelp settings={settings} onCheck={() => void update(api.settings())} />
              <Spending settings={settings} onChange={(what) => void change(what)} />
            </>
          )}
          <p className="hint">A change applies from the next reply.</p>
          <button type="button" className="button" onClick={() => dialog.current?.close()}>
            Done
          </button>
        </div>
      </dialog>
    </>
  );
}

function KeyHelp({ settings, onCheck }: { settings: Settings; onCheck: () => void }) {
  if (settings.key_status === "ready") {
    return <p className="menu-note">Your OpenRouter key is set.</p>;
  }
  return (
    <div className="menu-note">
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

function Spending({
  settings,
  onChange,
}: {
  settings: Settings;
  onChange: (what: SettingsChange) => void;
}) {
  const { spent_usd: spent, monthly_limit_usd: limit } = settings;
  return (
    <div className="spending">
      <p id="spent">{dollars(spent)} spent this month</p>
      <meter
        aria-labelledby="spent"
        min={0}
        max={Math.max(limit, 0.01)}
        high={limit * 0.8}
        value={spent}
      />
      <label>
        Stop at $
        <input
          type="number"
          min={0}
          max={1000}
          step="any"
          key={limit}
          defaultValue={limit}
          onBlur={(event) => {
            const value = event.target.valueAsNumber;
            if (value >= 0 && value <= 1000 && value !== limit) {
              onChange({ monthly_limit_usd: value });
            } else event.target.value = String(limit);
          }}
        />
        a month
      </label>
    </div>
  );
}
