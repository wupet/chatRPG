import { useEffect, useSyncExternalStore } from "react";

import { CharactersPage } from "./pages/CharactersPage";
import { ChatsPage } from "./pages/ChatsPage";
import { GuidePage } from "./pages/GuidePage";
import { SettingsPage } from "./pages/SettingsPage";
import { TrashPage } from "./pages/TrashPage";
import { WorldPage } from "./pages/WorldPage";
import { WorldsPage } from "./pages/WorldsPage";
import { readRoute, type Route } from "./routes";
import { ShelfProvider } from "./shelf";
import { Sidebar } from "./Sidebar";
import { StoryPage } from "./story/StoryPage";
import { usePreferences } from "./ui/preferences";

function subscribe(changed: () => void) {
  window.addEventListener("hashchange", changed);
  return () => window.removeEventListener("hashchange", changed);
}

const TITLES = {
  worlds: "Worlds",
  chats: "My chats",
  trash: "Trash",
  characters: "My characters",
  settings: "Settings",
  guide: "Guide",
};

export function App() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  const route = readRoute(hash);
  const { collapsed } = usePreferences();
  // Pages about one thing set the title themselves, once they know its name.
  const title = "id" in route ? null : TITLES[route.page];
  useEffect(() => {
    if (title) document.title = title;
  }, [title]);

  const frame = ["frame", collapsed && "collapsed", route.page === "story" && "in-story"];
  return (
    <ShelfProvider at={hash}>
      <div className={frame.filter(Boolean).join(" ")}>
        <Sidebar route={route} />
        {/* The key gives each page a fresh start, so nothing carries over from the last one. */}
        <CurrentPage key={hash} route={route} />
      </div>
    </ShelfProvider>
  );
}

function CurrentPage({ route }: { route: Route }) {
  switch (route.page) {
    case "worlds":
      return <WorldsPage />;
    case "chats":
      return <ChatsPage />;
    case "trash":
      return <TrashPage />;
    case "characters":
      return <CharactersPage />;
    case "settings":
      return <SettingsPage />;
    case "guide":
      return <GuidePage />;
    case "world":
      return <WorldPage id={route.id} />;
    case "story":
      return <StoryPage id={route.id} />;
  }
}
