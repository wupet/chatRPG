import { describe, expect, it } from "vitest";

import type { Branch, Story, Turn } from "../api";
import { branchNews, turnsBefore } from "./useStory";

const branch = (id: number, name: string, kept = false) => ({ id, name, kept }) as Branch;
const story = (branch_id: number, ...branches: Branch[]) => ({ branch_id, branches }) as Story;

describe("branchNews", () => {
  const main = branch(1, "Main");
  it("says where the original went after an earlier move changed", () => {
    const said = branchNews(story(1, main), story(2, main, branch(2, "I wait")));
    expect(said?.text).toContain("“Main”");
    expect(said?.branch?.id).toBe(1);
  });
  it("says where undone turns went", () => {
    const said = branchNews(story(1, main), story(1, main, branch(2, "I run", true)));
    expect(said?.text).toContain("“I run”");
    expect(said?.branch?.id).toBe(2);
  });
  it("says nothing about an ordinary turn, or a branch kept earlier", () => {
    const old = branch(2, "I run", true);
    expect(branchNews(story(1, main, old), story(1, main, old))).toBeNull();
  });
});

describe("turnsBefore", () => {
  const turns = [1, 2, 3].map((id) => ({ id }) as Turn);
  it("keeps everything for a new turn, and stops at one being written again", () => {
    expect(turnsBefore(turns, null)).toHaveLength(3);
    expect(turnsBefore(turns, 2).map((turn) => turn.id)).toEqual([1]);
  });
});
