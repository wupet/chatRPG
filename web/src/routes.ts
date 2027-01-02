export type Route =
  | { page: "worlds" | "chats" | "trash" | "characters" | "settings" | "guide" }
  | { page: "world" | "story"; id: string };

export const to = {
  worlds: "#/",
  chats: "#/chats",
  trash: "#/trash",
  characters: "#/characters",
  settings: "#/settings",
  guide: "#/guide",
  world: (id: string) => `#/world/${encodeURIComponent(id)}`,
  story: (id: string) => `#/story/${encodeURIComponent(id)}`,
};

/** Anything unknown leads to the worlds, so an old or mistyped address still opens. */
export function readRoute(hash: string): Route {
  const [, page, id] = /^#\/(\w+)(?:\/([^/]+))?$/.exec(hash) ?? [];
  if (id && (page === "world" || page === "story")) {
    try {
      return { page, id: decodeURIComponent(id) };
    } catch {
      return { page: "worlds" };
    }
  }
  switch (id ? undefined : page) {
    case "chats":
    case "trash":
    case "characters":
    case "settings":
    case "guide":
      return { page } as Route;
  }
  return { page: "worlds" };
}
