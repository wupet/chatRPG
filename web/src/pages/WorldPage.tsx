import { useCallback, useEffect, useState } from "react";

import { api, problemOf, type Problem, type WorldDetails } from "../api";
import { ChatList } from "../chats/ChatList";
import { to } from "../routes";
import { useShelf } from "../shelf";
import { Cover } from "../ui/Cover";
import { Icon } from "../ui/icons";
import { Notice } from "../ui/Notice";
import { Tags } from "../ui/Tags";
import { Loading, Page, TryAgain } from "./Page";

export function WorldPage({ id }: { id: string }) {
  const { stories } = useShelf();
  const [world, setWorld] = useState<WorldDetails | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [starting, setStarting] = useState(false);

  const load = useCallback(
    () =>
      api.world(id).then(
        (loaded) => {
          setWorld(loaded);
          setProblem(null);
          document.title = loaded.name;
        },
        (error: unknown) => setProblem(problemOf(error)),
      ),
    [id],
  );
  useEffect(() => void load(), [load]);

  async function start() {
    setStarting(true);
    setProblem(null);
    try {
      window.location.assign(to.story((await api.createStory(id)).id));
    } catch (error) {
      setProblem(problemOf(error));
      setStarting(false);
    }
  }

  const chats = stories?.filter((chat) => chat.world_id === id) ?? [];
  return (
    <Page>
      <a className="back-link" href={to.worlds}>
        <Icon name="back" />
        Worlds
      </a>
      {!world && problem && <TryAgain problem={problem} onRetry={() => void load()} />}
      {!world && !problem && <Loading what="Loading this world" />}
      {world && (
        <>
          <header className="world-hero">
            <Cover cover={world.cover} />
            <div className="world-hero-text">
              <h1>{world.name}</h1>
              <Tags tags={world.tags} />
              <p>{world.summary}</p>
              <button
                type="button"
                className="button large"
                disabled={starting}
                onClick={() => void start()}
              >
                {starting ? "Starting…" : "Start a chat"}
              </button>
              {problem && <Notice problem={problem} />}
            </div>
          </header>
          <div className="world-details">
            <div>
              {chats.length > 0 && (
                <section aria-labelledby="your-chats">
                  <h2 id="your-chats">Your chats in this world</h2>
                  <ChatList chats={chats} inWorld />
                </section>
              )}
              {world.description && (
                <section aria-labelledby="about">
                  <h2 id="about">About this world</h2>
                  {world.description.split(/\n\s*\n/).map((part) => (
                    <p key={part}>{part}</p>
                  ))}
                </section>
              )}
              {world.characters.length > 0 && (
                <section aria-labelledby="people">
                  <h2 id="people">Characters</h2>
                  <ul className="people">
                    {world.characters.map((person) => (
                      <li key={person.name}>
                        <strong>{person.name}</strong>
                        <p>{person.about}</p>
                      </li>
                    ))}
                  </ul>
                </section>
              )}
            </div>
            <div>
              {world.tone && (
                <section aria-labelledby="tone">
                  <h2 id="tone">Tone</h2>
                  <p>{world.tone}</p>
                </section>
              )}
              {world.content_notes.length > 0 && (
                <section aria-labelledby="notes">
                  <h2 id="notes">Content notes</h2>
                  <ul>
                    {world.content_notes.map((note) => (
                      <li key={note}>{note}</li>
                    ))}
                  </ul>
                </section>
              )}
              {world.suggested_settings.length > 0 && (
                <section aria-labelledby="suggested">
                  <h2 id="suggested">Suggested settings</h2>
                  <Pairs
                    pairs={world.suggested_settings.map((item) => [item.name, item.value])}
                  />
                  <p className="meta">For options that arrive in a later version.</p>
                </section>
              )}
              <section aria-labelledby="made-by">
                <h2 id="made-by">About the files</h2>
                <Pairs
                  pairs={[
                    ["Author", world.author],
                    ["License", world.license],
                    ["Version", world.version],
                  ]}
                />
              </section>
            </div>
          </div>
        </>
      )}
    </Page>
  );
}

function Pairs({ pairs }: { pairs: [string, string][] }) {
  return (
    <dl className="pairs">
      {pairs
        .filter(([, value]) => value)
        .map(([name, value]) => (
          <div key={name} style={{ display: "contents" }}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
    </dl>
  );
}
