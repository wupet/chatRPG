import { useState } from "react";

import type { Problem, Settings, SettingsChange } from "../api";
import { to } from "../routes";
import { useShelf } from "../shelf";
import { KeyHelp, ModelChoice } from "../ui/models";
import { dollars } from "../ui/money";
import { Notice } from "../ui/Notice";
import { INTERFACE, setPreferences, TEXT, usePreferences } from "../ui/preferences";
import { Range } from "../ui/Range";
import { Loading, Page, TryAgain } from "./Page";

export function SettingsPage() {
  const look = usePreferences();
  const { settings, problem, reload, change } = useShelf();
  const [refused, setRefused] = useState<Problem | null>(null);
  const save = async (what: SettingsChange) => setRefused(await change(what));

  return (
    <Page className="settings">
      <header className="page-head">
        <h1>Settings</h1>
        <a className="link" href={to.guide}>
          Read the guide
        </a>
      </header>
      <section aria-labelledby="look">
        <h2 id="look">Reading and display</h2>
        <Range
          label="Story text size"
          value={look.text}
          shown={`${look.text} px`}
          limits={TEXT}
          step={1}
          onChange={(text) => setPreferences({ text })}
        />
        <Range
          label="Interface size"
          value={look.interface}
          shown={`${look.interface}%`}
          limits={INTERFACE}
          step={5}
          onChange={(size) => setPreferences({ interface: size })}
        />
        <Segments
          label="Story font"
          value={look.face}
          options={{ serif: "Serif", sans: "Sans serif" }}
          onChange={(face) => setPreferences({ face })}
        />
        <Segments
          label="Colors"
          value={look.theme}
          options={{ system: "Same as system", light: "Light", dark: "Dark" }}
          onChange={(theme) => setPreferences({ theme })}
        />
        <div className="sample">
          <p className="reply">The rain stops at the door, as if it had been told to wait.</p>
        </div>
      </section>
      {problem && !settings && <TryAgain problem={problem} onRetry={() => void reload()} />}
      {!problem && !settings && <Loading what="Loading settings" />}
      {refused && <Notice problem={refused} />}
      {settings && (
        <>
          <section aria-labelledby="model">
            <h2 id="model">Model for new chats</h2>
            <ModelChoice
              settings={settings}
              chosen={settings.default_model}
              onChoose={(id) => void save({ default_model: id })}
            />
            <p className="meta">Chats you already have keep their own model.</p>
          </section>
          <section aria-labelledby="advanced">
            <h2 id="advanced">Advanced</h2>
            <details>
              <summary>Models for the other jobs</summary>
              <p className="meta">
                Each one uses the chat’s own model unless you choose another here.
              </p>
              {settings.jobs.map((job) => (
                <div className="setting" key={job.id}>
                  <label htmlFor={`job-${job.id}`}>
                    {job.name}
                    <span className="meta">{job.about}</span>
                  </label>
                  <select
                    id={`job-${job.id}`}
                    className="field"
                    value={job.model ?? ""}
                    onChange={(event) =>
                      void save({
                        job_models: { [job.id]: event.target.value || null },
                      })
                    }
                  >
                    <option value="">Same as the chat</option>
                    {settings.models.map((model) => (
                      <option key={model.id} value={model.id}>
                        {model.label}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </details>
          </section>
          <section aria-labelledby="key">
            <h2 id="key">OpenRouter key</h2>
            <KeyHelp settings={settings} onCheck={() => void reload()} />
          </section>
          <section aria-labelledby="spending">
            <h2 id="spending">Spending</h2>
            <Spending settings={settings} onChange={(what) => void save(what)} />
          </section>
        </>
      )}
    </Page>
  );
}

function Segments<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: Record<T, string>;
  onChange: (value: T) => void;
}) {
  return (
    <fieldset className="setting" aria-label={label}>
      <span aria-hidden="true">{label}</span>
      <div className="segments">
        {(Object.entries(options) as [T, string][]).map(([key, text]) => (
          <label key={key}>
            <input
              type="radio"
              name={label}
              checked={key === value}
              onChange={() => onChange(key)}
            />
            {text}
          </label>
        ))}
      </div>
    </fieldset>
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
          className="field"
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
