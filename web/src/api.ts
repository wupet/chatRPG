import type { components } from "./schema";

type Schemas = components["schemas"];
export type Problem = Schemas["Problem"];
export type Story = Schemas["StoryView"];
export type Turn = Schemas["TurnView"];
export type Move = Schemas["MoveView"];
export type StorySummary = Schemas["StorySummary"];
export type StoryChange = Schemas["StoryChange"];
export type World = Schemas["WorldView"];
export type WorldDetails = Schemas["WorldDetailsView"];
export type CoverInfo = Schemas["CoverView"];
export type Settings = Schemas["SettingsView"];
export type SettingsChange = Schemas["SettingsChange"];
export type StreamEvent = Schemas["StreamEvent"];

/** An error whose message is ready to show. */
export class ApiProblem extends Error {
  constructor(readonly problem: Problem) {
    super(problem.title);
  }
}

export const OFFLINE: Problem = {
  code: "offline",
  title: "The app isn't running",
  help: "Start it again with “uv run play”, then try again. Everything up to now is saved.",
};

export function problemOf(error: unknown): Problem {
  if (error instanceof ApiProblem) return error.problem;
  return {
    code: "page",
    title: "Something went wrong on this page",
    help: "Reload the page. Your story is saved.",
  };
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiProblem(OFFLINE);
  }
  if (response.status === 204) return undefined as T;
  const answer: unknown = await response.json().catch(() => null);
  if (!response.ok || answer === null) {
    const known = answer as Partial<Problem> | null;
    throw known?.title && known.help && known.code
      ? new ApiProblem(known as Problem)
      : new ApiProblem({ ...problemOf(null), code: "internal" });
  }
  return answer as T;
}

const story = (id: string) => `/stories/${encodeURIComponent(id)}`;
const move = (id: string, moveId: number) => `${story(id)}/moves/${moveId}`;

export const api = {
  worlds: () => call<World[]>("GET", "/worlds"),
  world: (id: string) => call<WorldDetails>("GET", `/worlds/${encodeURIComponent(id)}`),
  stories: () => call<StorySummary[]>("GET", "/stories"),
  createStory: (worldId: string) => call<Story>("POST", "/stories", { world_id: worldId }),
  story: (id: string) => call<Story>("GET", story(id)),
  changeStory: (id: string, change: StoryChange) => call<Story>("PATCH", story(id), change),
  deleteStory: (id: string) => call<void>("DELETE", story(id)),
  suggestName: (id: string) => call<{ name: string }>("GET", `${story(id)}/suggested-name`),
  send: (id: string, text: string, expectedTurn: number) =>
    call<Move>("POST", `${story(id)}/moves`, { text, expected_turn: expectedTurn }),
  retry: (id: string, moveId: number) => call<Move>("POST", `${move(id, moveId)}/retry`),
  stop: (id: string, moveId: number) => call<void>("POST", `${move(id, moveId)}/stop`),
  discard: (id: string, moveId: number) => call<void>("DELETE", move(id, moveId)),
  timing: (id: string, moveId: number, ms: number) =>
    call<void>("POST", `${move(id, moveId)}/timing`, { first_word_ms: Math.round(ms) }),
  settings: () => call<Settings>("GET", "/settings"),
  changeSettings: (change: SettingsChange) => call<Settings>("PATCH", "/settings", change),
  streamUrl: (id: string, moveId: number) => `/api${move(id, moveId)}/stream`,
};
