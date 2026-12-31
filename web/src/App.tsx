import { useSyncExternalStore } from "react";

import { Library } from "./library/Library";
import { StoryPage } from "./story/StoryPage";

function subscribe(changed: () => void) {
  window.addEventListener("hashchange", changed);
  return () => window.removeEventListener("hashchange", changed);
}

export function App() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  const storyId = /^#\/story\/([^/]+)$/.exec(hash)?.[1];
  // The key gives each story a fresh page, so nothing carries over from the last one.
  return storyId ? <StoryPage key={storyId} id={decodeURIComponent(storyId)} /> : <Library />;
}
