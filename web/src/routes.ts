export type Route =
  | { page: "worlds" | "chats" | "characters" | "settings" | "guide" }
  | { page: "world" | "story"; id: string };

export const to = {
  worlds: "#/",
  chats: "#/chats",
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
  if (!id && (page === "chats" || page === "characters" || page === "settings" || page === "guide"))
    return { page };
  return { page: "worlds" };
}
