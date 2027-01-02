import { expect, it } from "vitest";

import { readRoute, to } from "./routes";

it("reads back every address it makes", () => {
  expect(readRoute(to.worlds)).toEqual({ page: "worlds" });
  expect(readRoute(to.chats)).toEqual({ page: "chats" });
  expect(readRoute(to.trash)).toEqual({ page: "trash" });
  expect(readRoute(to.characters)).toEqual({ page: "characters" });
  expect(readRoute(to.guide)).toEqual({ page: "guide" });
  expect(readRoute(to.world("a b"))).toEqual({ page: "world", id: "a b" });
  expect(readRoute(to.story("é/1"))).toEqual({ page: "story", id: "é/1" });
});

it.each(["", "#", "#/nope", "#/story", "#/story/%", "#/chats/1"])("%s opens the worlds", (hash) => {
  expect(readRoute(hash)).toEqual({ page: "worlds" });
});
