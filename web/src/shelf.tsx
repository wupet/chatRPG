import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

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

const load = () => Promise.all([api.worlds(), api.stories(), api.settings()]);

/** Loads again whenever `at` changes, since a chat may have moved on since the last page. */
export function ShelfProvider({ at, children }: { at: string; children: React.ReactNode }) {
  const [worlds, setWorlds] = useState<World[] | null>(null);
  const [stories, setStories] = useState<StorySummary[] | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);

  const show = useCallback(([worlds, stories, settings]: Awaited<ReturnType<typeof load>>) => {
    setWorlds(worlds);
    setStories(stories);
    setSettings(settings);
    setProblem(null);
  }, []);

  useEffect(() => {
    let current = true;
    load().then(
      (loaded) => current && show(loaded),
      (error: unknown) => current && setProblem(problemOf(error)),
    );
    return () => {
      current = false;
    };
  }, [at, show]);

  const shelf = useMemo<Shelf>(
    () => ({
      worlds,
      stories,
      settings,
      problem,
      reload: () => load().then(show, (error: unknown) => setProblem(problemOf(error))),
      change: async (what) => {
        // Show the choice at once, and go back to the old one if it couldn't be saved.
        if (settings && what.default_model)
          setSettings({ ...settings, default_model: what.default_model });
        try {
          setSettings(await api.changeSettings(what));
          return null;
        } catch (error) {
          setSettings(settings);
          return problemOf(error);
        }
      },
    }),
    [worlds, stories, settings, problem, show],
  );
  return <Context value={shelf}>{children}</Context>;
}
