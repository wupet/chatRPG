import { useEffect, useState } from "react";

import { api, problemOf, type Problem, type StorySummary, type World } from "../api";
import { ModelMenu } from "../ModelMenu";
import { Notice } from "../Notice";
import { ago } from "./ago";

const link = (id: string) => `#/story/${encodeURIComponent(id)}`;
const turns = (count: number) =>
  count === 0 ? "Not started yet" : count === 1 ? "1 turn" : `${count} turns`;

export function Library() {
  const [shelf, setShelf] = useState<{ stories: StorySummary[]; worlds: World[] } | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [starting, setStarting] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    document.title = "Stories";
    let current = true;
    Promise.all([api.stories(), api.worlds()]).then(
      ([stories, worlds]) => {
        if (!current) return;
        setShelf({ stories, worlds });
        setProblem(null);
      },
      (error: unknown) => current && setProblem(problemOf(error)),
    );
    return () => {
      current = false;
    };
  }, [attempt]);

  async function start(world: World) {
    setStarting(world.id);
    setProblem(null);
    try {
      window.location.assign(link((await api.createStory(world.id)).id));
    } catch (error) {
      setProblem(problemOf(error));
      setStarting(null);
    }
  }

  const playable = shelf?.stories.filter((story) => !story.problem) ?? [];
  const broken = shelf?.stories.filter((story) => story.problem) ?? [];
  const [latest, ...older] = playable;

  return (
    <div className="page">
      <header className="bar">
        <h1>Stories</h1>
        <ModelMenu />
      </header>
      <main className="library" aria-busy={!shelf && !problem}>
        {problem && (
          <Notice problem={problem}>
            <button type="button" className="button" onClick={() => setAttempt((n) => n + 1)}>
              Try again
            </button>
          </Notice>
        )}
        {!shelf && !problem && (
          <div className="skeleton" aria-hidden="true">
            <i /> <i /> <i />
          </div>
        )}
        {latest && (
          <section aria-labelledby="continue">
            <h2 id="continue">Pick up where you left off</h2>
            <a className="latest-story" href={link(latest.id)}>
              <span className="last-line">{latest.last_line}</span>
              <span className="about">
                <strong>{latest.title}</strong>
                <span>{turns(latest.turn_count)}</span>
                <span>{ago(latest.last_opened)}</span>
              </span>
            </a>
            {older.length > 0 && (
              <ul className="older">
                {older.map((story) => (
                  <li key={story.id}>
                    <a href={link(story.id)}>
                      <span className="about">
                        <strong>{story.title}</strong>
                        <span>{turns(story.turn_count)}</span>
                        <span>{ago(story.last_opened)}</span>
                      </span>
                      <span className="older-line">{story.last_line}</span>
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
        {broken.map((story) => (
          <div key={story.id} className="broken">
            <strong>{story.title}.story</strong>
            <p>
              {story.problem?.title}. {story.problem?.help}
            </p>
          </div>
        ))}
        {shelf && (
          <section aria-labelledby="begin">
            <h2 id="begin">{latest ? "Start something new" : "Choose where to begin"}</h2>
            {shelf.worlds.length === 0 && (
              <p>No worlds found. Put a world folder in “packs”, then restart the app.</p>
            )}
            <ul className="worlds">
              {shelf.worlds.map((world) => (
                <li key={world.id}>
                  <p className="first-line">{world.first_line}</p>
                  <div>
                    <h3>{world.name}</h3>
                    <p>{world.summary}</p>
                    <button
                      type="button"
                      className="button"
                      aria-label={`Start ${world.name}`}
                      disabled={starting !== null}
                      onClick={() => void start(world)}
                    >
                      {starting === world.id ? "Starting…" : "Start this story"}
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        )}
      </main>
    </div>
  );
}
