import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import {
  api,
  problemOf,
  type Problem,
  type Settings,
  type SettingsChange,
  type StorySummary,
  type World,
} from "./api";

/** What the sidebar and several pages share: the worlds, the chats and the settings. */
interface Shelf {
  worlds: World[] | null;
  stories: StorySummary[] | null;
  settings: Settings | null;
  problem: Problem | null;
  reload: () => Promise<void>;
  /** Changes a setting. Returns what went wrong, if anything did. */
  change: (what: SettingsChange) => Promise<Problem | null>;
}

const Context = createContext<Shelf | null>(null);

export function useShelf(): Shelf {
  const shelf = useContext(Context);
  if (!shelf) throw new Error("useShelf needs a ShelfProvider");
  return shelf;
}

/** The settings as they will be, for what is shown before it is saved. */
const changed = (settings: Settings, what: SettingsChange): Settings => ({
  ...settings,
  default_model: what.default_model ?? settings.default_model,
  spoilers: what.spoilers ?? settings.spoilers,
  models: settings.models.map((model) => {
    const change = what.helpers?.[model.id];
    return {
      ...model,
      plan: change?.plan ?? model.plan,
      check: change?.check ?? model.check,
    };
  }),
});

const load = () => Promise.all([api.worlds(), api.stories(), api.settings()]);

/** Loads again whenever `at` changes, since a chat may have moved on since the last page. */
export function ShelfProvider({ at, children }: { at: string; children: React.ReactNode }) {
  const [worlds, setWorlds] = useState<World[] | null>(null);
  const [stories, setStories] = useState<StorySummary[] | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);

  // Answers can arrive out of order. An older one never replaces a newer one.
  const loads = useRef(0);
  const edits = useRef(0);

  const reload = useCallback(() => {
    const mine = ++loads.current;
    const edit = edits.current;
    return load().then(
      ([worlds, stories, settings]) => {
        if (mine !== loads.current) return;
        setWorlds(worlds);
        setStories(stories);
        if (edit === edits.current) setSettings(settings);
        setProblem(null);
      },
      (error: unknown) => {
        if (mine === loads.current) setProblem(problemOf(error));
      },
    );
  }, []);

  useEffect(() => void reload(), [at, reload]);

  const shelf = useMemo<Shelf>(
    () => ({
      worlds,
      stories,
      settings,
      problem,
      reload,
      change: async (what) => {
        const mine = ++edits.current;
        // Show the choice at once, and go back to the old one if it couldn't be saved.
        if (settings) setSettings(changed(settings, what));
        let saved = settings;
        let refused: Problem | null = null;
        try {
          saved = await api.changeSettings(what);
        } catch (error) {
          refused = problemOf(error);
        }
        if (mine === edits.current) {
          edits.current += 1; // a load that began before this answer is out of date too
          setSettings(saved);
        }
        return refused;
      },
    }),
    [worlds, stories, settings, problem, reload],
  );
  return <Context value={shelf}>{children}</Context>;
}
