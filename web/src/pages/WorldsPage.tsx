import { useState } from "react";

import { to } from "../routes";
import { useShelf } from "../shelf";
import { Cover } from "../ui/Cover";
import { matches } from "../ui/match";
import { Search } from "../ui/Search";
import { Tags } from "../ui/Tags";
import { Loading, Page, TryAgain } from "./Page";

export function WorldsPage() {
  const { worlds, problem, reload } = useShelf();
  const [search, setSearch] = useState("");
  const found = worlds?.filter((world) =>
    matches(search, [world.name, world.summary, ...world.tags]),
  );
  return (
    <Page>
      <header className="page-head">
        <h1>Worlds</h1>
        {!!worlds?.length && <Search label="Search worlds" value={search} onChange={setSearch} />}
      </header>
      {problem && !worlds && <TryAgain problem={problem} onRetry={() => void reload()} />}
      {!worlds && !problem && <Loading what="Loading worlds" />}
      {worlds?.length === 0 && (
        <p>No worlds found. Put a world folder in “packs”, then restart the app.</p>
      )}
      {!!worlds?.length && found?.length === 0 && (
        <p role="status">No worlds match “{search.trim()}”.</p>
      )}
      <ul className="world-grid">
        {found?.map((world) => (
          <li key={world.id}>
            <a className="world-card" href={to.world(world.id)}>
              <Cover cover={world.cover} />
              <div className="world-card-text">
                <h2>{world.name}</h2>
                <Tags tags={world.tags} />
                <p>{world.summary}</p>
              </div>
            </a>
          </li>
        ))}
      </ul>
    </Page>
  );
}
