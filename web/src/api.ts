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
export type StorySettings = Schemas["StorySettings"];
export type Character = Schemas["PlayerCharacter"];
export type Persona = Schemas["PersonaView"];
export type Label = Schemas["Label"];
export type Choice = Schemas["ChoiceView"];
export type Options = Schemas["OptionsView"];
export type Branch = Schemas["BranchView"];
export type Part = Schemas["PartView"];
export type Aside = Schemas["AsideView"];
export type Repair = Schemas["RepairView"];
export type Plan = Schemas["PlanView"];
export type Memory = Schemas["MemoryView"];
export type Card = Schemas["CardView"];
export type Fact = Schemas["FactView"];
export type Unknown = Schemas["UnknownView"];
export type Backup = Schemas["BackupView"];
export type Trashed = Schemas["TrashedView"];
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
  personas: () => call<Persona[]>("GET", "/personas"),
  addPersona: (character: Character, isDefault?: boolean) =>
    call<Persona[]>("POST", "/personas", { character, default: isDefault }),
  changePersona: (id: string, character: Character, isDefault?: boolean) =>
    call<Persona[]>("PUT", `/personas/${encodeURIComponent(id)}`, {
      character,
      default: isDefault,
    }),
  deletePersona: (id: string) => call<Persona[]>("DELETE", `/personas/${encodeURIComponent(id)}`),
  options: () => call<Options>("GET", "/story-options"),
  createStory: (worldId: string, settings: StorySettings) =>
    call<Story>("POST", "/stories", { world_id: worldId, settings }),
  story: (id: string) => call<Story>("GET", story(id)),
  changeStory: (id: string, change: StoryChange) => call<Story>("PATCH", story(id), change),
  /** Moves it to the trash. */
  deleteStory: (id: string) => call<void>("DELETE", story(id)),
  backups: (id: string) => call<Backup[]>("GET", `${story(id)}/backups`),
  restoreBackup: (id: string, backup: string) =>
    call<void>("POST", `${story(id)}/backups/${encodeURIComponent(backup)}/restore`),
  trash: () => call<Trashed[]>("GET", "/trash"),
  undelete: (trashId: string) =>
    call<void>("POST", `/trash/${encodeURIComponent(trashId)}/restore`),
  removeForGood: (trashId: string) => call<void>("DELETE", `/trash/${encodeURIComponent(trashId)}`),
  emptyTrash: () => call<void>("DELETE", "/trash"),
  suggestName: (id: string) => call<{ name: string }>("GET", `${story(id)}/suggested-name`),
  send: (id: string, text: string, expectedTurn: number) =>
    call<Move>("POST", `${story(id)}/moves`, {
      text,
      expected_turn: expectedTurn,
    }),
  continue: (id: string, head: number) =>
    call<Move>("POST", `${story(id)}/continue`, { expected_turn: head }),
  again: (id: string, turnId: number, head: number, how: { text?: string; note?: string }) =>
    call<Move>("POST", `${story(id)}/turns/${turnId}/again`, {
      ...how,
      expected_turn: head,
    }),
  undo: (id: string, head: number) =>
    call<Story>("POST", `${story(id)}/undo`, { expected_turn: head }),
  redo: (id: string, head: number) =>
    call<Story>("POST", `${story(id)}/redo`, { expected_turn: head }),
  chooseVersion: (id: string, turnId: number, head: number) =>
    call<Story>("POST", `${story(id)}/turns/${turnId}/choose`, {
      expected_turn: head,
    }),
  openBranch: (id: string, branchId: number) =>
    call<Story>("POST", `${story(id)}/branches/${branchId}/open`),
  renameBranch: (id: string, branchId: number, name: string) =>
    call<Story>("PATCH", `${story(id)}/branches/${branchId}`, { name }),
  changeStorySettings: (id: string, settings: StorySettings, head: number) =>
    call<Story>("PUT", `${story(id)}/settings`, {
      settings,
      expected_turn: head,
    }),
  /** Moves to choose from, or one fuller version of `text`. `earlier` holds those already seen. */
  drafts: (id: string, text: string, earlier: string[]) =>
    call<{ drafts: string[] }>("POST", `${story(id)}/drafts`, {
      text,
      earlier,
    }),
  plan: (id: string, turnId: number) => call<Plan>("GET", `${story(id)}/turns/${turnId}/plan`),
  memory: (id: string) => call<Memory>("GET", `${story(id)}/memory`),
  unknown: (id: string) => call<Unknown[]>("GET", `${story(id)}/memory/unknown`),
  recordSoFar: (id: string, head: number) =>
    call<Story>("POST", `${story(id)}/memory/record`, { expected_turn: head }),
  lookUp: (id: string, turnId: number, words: string) =>
    call<{ text: string }>("POST", `${story(id)}/lookup`, {
      turn_id: turnId,
      words,
    }),
  asides: (id: string) => call<Aside[]>("GET", `${story(id)}/asides`),
  ask: (id: string, text: string) => call<Aside[]>("POST", `${story(id)}/asides`, { text }),
  decide: (id: string, asideId: number, accept: boolean, head: number) =>
    call<Story>("POST", `${story(id)}/asides/${asideId}`, {
      accept,
      expected_turn: head,
    }),
  retry: (id: string, moveId: number) => call<Move>("POST", `${move(id, moveId)}/retry`),
  sendAnyway: (id: string, moveId: number, how: string) =>
    call<Move>("POST", `${move(id, moveId)}/anyway`, { how }),
  stop: (id: string, moveId: number) => call<void>("POST", `${move(id, moveId)}/stop`),
  discard: (id: string, moveId: number) => call<void>("DELETE", move(id, moveId)),
  flag: (id: string, turnId: number, note: string) =>
    call<void>("PUT", `${story(id)}/turns/${turnId}/flag`, { note }),
  unflag: (id: string, turnId: number) =>
    call<void>("DELETE", `${story(id)}/turns/${turnId}/flag`),
  timing: (id: string, moveId: number, ms: number) =>
    call<void>("POST", `${move(id, moveId)}/timing`, {
      first_word_ms: Math.round(ms),
    }),
  settings: () => call<Settings>("GET", "/settings"),
  changeSettings: (change: SettingsChange) => call<Settings>("PATCH", "/settings", change),
  streamUrl: (id: string, moveId: number) => `/api${move(id, moveId)}/stream`,
};
