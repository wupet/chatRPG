import { useCallback, useEffect, useEffectEvent, useReducer, useRef } from "react";

import {
  api,
  problemOf,
  type Move,
  type Problem,
  type Story,
  type StoryChange,
  type StreamEvent,
  type Turn,
} from "../api";

/** The reply being written now. */
export interface Live {
  move: Move;
  text: string;
  /** How much was already written when this page joined. */
  alreadySeen: number;
  /** Set once the reply is saved. The words may still be appearing on the page. */
  saved: Turn | null;
  /** Every word is there, and the checks are still running. */
  written: boolean;
  connected: boolean;
  /** When Send was pressed on this page, for timing. */
  sentAt: number | null;
  /** The whole story once the reply is in it. Shown when the words have finished appearing. */
  next: Story | null;
}

/** Something that changed where it can't be seen, said once below the story. */
export interface Said {
  text: string;
  /** A branch worth going to from here. */
  branch?: { id: number; label: string };
}

interface State {
  story: Story | null;
  live: Live | null;
  /** Why the story couldn't be opened. */
  blocked: Problem | null;
  /** A problem to mention while the story stays readable. */
  notice: Problem | null;
  said: Said | null;
  busy: boolean;
  /** A move that is sent once the reply before it is saved. */
  queued: string | null;
  /** A queued move that couldn't be sent, on its way back into the box. */
  returned: { text: string } | null;
  /** Counts the jumps to another place in the story, which bring the newest turn into view. */
  jumps: number;
}

type Action =
  | { type: "opened"; story: Story; notice?: Problem }
  | { type: "moved"; story: Story; said: Said | null; jump: boolean }
  | { type: "fresh"; moveId: number; story: Story }
  | { type: "blocked"; problem: Problem }
  | { type: "asked" }
  | { type: "refused"; problem: Problem }
  | { type: "started"; move: Move; sentAt: number }
  | { type: "stream"; moveId: number; event: StreamEvent }
  | { type: "connection"; connected: boolean }
  | { type: "settled" }
  | { type: "queued"; text: string }
  | { type: "unqueued"; back: boolean }
  | { type: "discarded" }
  | { type: "details"; story: Partial<Story> }
  | { type: "flagged"; turnId: number; flag: string | null }
  | { type: "dismissed" };

const follow = (move: Move, sentAt: number | null): Live => ({
  move,
  text: "",
  alreadySeen: 0,
  saved: null,
  written: false,
  connected: true,
  sentAt,
  next: null,
});

/** The turns that stay on the page while one of them is written again. */
export const turnsBefore = (turns: Turn[], replaces: number | null): Turn[] => {
  const at = replaces === null ? -1 : turns.findIndex((turn) => turn.id === replaces);
  return at < 0 ? turns : turns.slice(0, at);
};

/** What to say when a new reply also changed the branches, because nothing else shows it. */
export function branchNews(before: Story, after: Story): Said | null {
  const known = new Set(before.branches.map((branch) => branch.id));
  if (after.branch_id !== before.branch_id) {
    const left = after.branches.find((branch) => branch.id === before.branch_id);
    if (left && !known.has(after.branch_id))
      return {
        text: `This is a new branch. The original is kept as “${left.name}”.`,
        branch: { id: left.id, label: "Go back to it" },
      };
  }
  const kept = after.branches.find((branch) => branch.kept && !known.has(branch.id));
  return kept
    ? {
        text: `What you undid is kept as a branch, “${kept.name}”.`,
        branch: { id: kept.id, label: "Go back to it" },
      }
    : null;
}

/** Move a saved reply from the live area into the story. */
function settle(state: State): State {
  const { story, live } = state;
  if (!story || !live?.saved) return state;
  if (live.next)
    return {
      ...state,
      live: null,
      story: live.next,
      said: branchNews(story, live.next),
    };
  // The rest of the story hasn't arrived yet. It replaces this when it does.
  const turns = [...turnsBefore(story.turns, live.move.replaces), live.saved];
  return {
    ...state,
    live: null,
    story: { ...story, turns, head: live.saved.id },
  };
}

/** Nothing typed is lost: a move that can't be sent goes back into the box. */
const giveBack = (state: State) =>
  state.queued === null ? state.returned : { text: state.queued };

function reduce(state: State, action: Action): State {
  switch (action.type) {
    case "opened": {
      const { story } = action;
      const running = story.open_move && !story.open_move.problem ? story.open_move : null;
      return {
        story: { ...story, open_move: running ? null : story.open_move },
        live: running ? follow(running, null) : null,
        blocked: null,
        notice: action.notice ?? null,
        said: null,
        busy: false,
        queued: null,
        returned: giveBack(state),
        jumps: state.jumps,
      };
    }
    case "moved":
      return {
        story: action.story,
        live: null,
        blocked: null,
        notice: null,
        said: action.said,
        busy: false,
        queued: null,
        returned: giveBack(state),
        jumps: state.jumps + (action.jump ? 1 : 0),
      };
    case "fresh": {
      const { live, story } = state;
      if (live) {
        if (live.move.id !== action.moveId) return state;
        return { ...state, live: { ...live, next: action.story } };
      }
      // It took longer than the words did. A newer change on this page wins over it.
      if (story?.head !== action.story.head) return state;
      return {
        ...state,
        story: action.story,
        said: branchNews(story, action.story) ?? state.said,
      };
    }
    case "blocked":
      return { ...state, blocked: action.problem, busy: false };
    case "asked":
      return { ...state, busy: true, notice: null, said: null };
    case "refused":
      return { ...state, busy: false, notice: action.problem };
    case "started": {
      const next = settle(state);
      if (!next.story) return state;
      return {
        ...next,
        busy: false,
        story: { ...next.story, open_move: null },
        live: follow(action.move, action.sentAt),
      };
    }
    case "stream": {
      const { live, story } = state;
      if (!live || !story || live.move.id !== action.moveId) return state;
      const event = action.event;
      switch (event.type) {
        case "snapshot":
          return {
            ...state,
            live: {
              ...live,
              connected: true,
              text: event.text,
              alreadySeen: live.sentAt === null ? event.text.length : live.alreadySeen,
            },
          };
        case "delta":
          return {
            ...state,
            live: { ...live, connected: true, text: live.text + event.text },
          };
        case "written":
          return { ...state, live: { ...live, connected: true, written: true } };
        case "saved":
          return {
            ...state,
            live: { ...live, saved: event.turn, text: event.turn.reply },
          };
        case "stopped":
          return {
            ...state,
            live: null,
            queued: null,
            returned: giveBack(state),
            story: { ...story, open_move: event.move },
          };
      }
      return state;
    }
    case "connection":
      return state.live
        ? { ...state, live: { ...state.live, connected: action.connected } }
        : state;
    case "settled":
      return settle(state);
    case "queued":
      return { ...state, queued: action.text, notice: null };
    case "unqueued":
      return { ...state, queued: null, returned: action.back ? giveBack(state) : state.returned };
    case "discarded":
      return state.story
        ? { ...state, busy: false, story: { ...state.story, open_move: null } }
        : state;
    case "details": {
      // Everything about the chat except its turns, which this page is already following.
      const { story } = state;
      return story ? { ...state, busy: false, story: { ...story, ...action.story } } : state;
    }
    case "flagged": {
      const mark = (story: Story) => ({
        ...story,
        turns: story.turns.map((turn) =>
          turn.id === action.turnId ? { ...turn, flag: action.flag } : turn,
        ),
      });
      const { story, live } = state;
      if (!story) return state;
      return {
        ...state,
        story: mark(story),
        live: live?.next ? { ...live, next: mark(live.next) } : live,
      };
    }
    case "dismissed":
      return { ...state, notice: null, said: null };
  }
}

const details = ({ title, model, spent_usd }: Story) => ({
  title,
  model,
  spent_usd,
});

const OUT_OF_DATE = ["story_moved_on", "move_unfinished", "move_not_found", "nothing_there"];

export function useStory(id: string) {
  const [state, dispatch] = useReducer(reduce, {
    story: null,
    live: null,
    blocked: null,
    notice: null,
    said: null,
    busy: false,
    queued: null,
    returned: null,
    jumps: 0,
  });
  const firstWordMs = useRef<number | null>(null);

  const open = useCallback(
    async (notice?: Problem) => {
      try {
        dispatch({ type: "opened", story: await api.story(id), notice });
      } catch (error) {
        dispatch({ type: "blocked", problem: problemOf(error) });
      }
    },
    [id],
  );

  useEffect(() => {
    let current = true;
    api.story(id).then(
      (story) => current && dispatch({ type: "opened", story }),
      (error: unknown) => current && dispatch({ type: "blocked", problem: problemOf(error) }),
    );
    return () => {
      current = false;
    };
  }, [id]);

  // Follow the reply. The browser reconnects by itself, and the server then sends the whole text
  // so far, so a dropped connection never leaves a gap.
  // Reopening the story gives a new move object, which starts a new connection.
  const following = state.live && !state.live.saved ? state.live.move : null;
  useEffect(() => {
    if (following === null) return;
    const source = new EventSource(api.streamUrl(id, following.id));
    let reopening = 0;
    source.onmessage = (message: MessageEvent<string>) => {
      const event = JSON.parse(message.data) as StreamEvent;
      dispatch({ type: "stream", moveId: following.id, event });
      if (event.type === "saved" || event.type === "stopped") source.close();
    };
    source.onerror = () => {
      dispatch({ type: "connection", connected: false });
      if (source.readyState === EventSource.CLOSED) {
        window.clearInterval(reopening);
        reopening = window.setInterval(() => void open(), 2000); // until one works
      }
    };
    return () => {
      source.close();
      window.clearInterval(reopening);
    };
  }, [id, following, open]);

  // A saved reply can change more than one turn, such as the versions and the branches.
  const saved = state.live?.saved ? state.live.move.id : null;
  useEffect(() => {
    if (saved === null) return;
    api.story(id).then(
      (story) => dispatch({ type: "fresh", moveId: saved, story }),
      () => undefined, // the reply itself is already here
    );
  }, [id, saved]);

  const savedMove = state.live?.saved?.move_id ?? null;
  const reportTiming = useCallback(() => {
    if (savedMove !== null && firstWordMs.current !== null) {
      api.timing(id, savedMove, firstWordMs.current).catch(() => undefined);
      firstWordMs.current = null;
    }
  }, [id, savedMove]);

  /** Runs a request, and shows what went wrong if it fails. */
  async function attempt(request: () => Promise<void>): Promise<boolean> {
    dispatch({ type: "asked" });
    try {
      await request();
      return true;
    } catch (error) {
      const problem = problemOf(error);
      if (OUT_OF_DATE.includes(problem.code)) await open(problem);
      else dispatch({ type: "refused", problem });
      return false;
    }
  }

  /** Asks for a reply and follows it. */
  const write = (request: () => Promise<Move>) =>
    attempt(async () => {
      const sentAt = performance.now();
      dispatch({ type: "started", move: await request(), sentAt });
    });
  /** Goes to another place in the story. */
  const move = (request: () => Promise<Story>, said: Said | null = null, jump = true) =>
    attempt(async () => dispatch({ type: "moved", story: await request(), said, jump }));

  const head = state.live?.next?.head ?? state.live?.saved?.id ?? state.story?.head ?? 0;

  // The reply is saved, so the move that waited for it can go.
  const { queued, live } = state;
  const sendQueued = useEffectEvent(async (text: string) => {
    if (await write(() => api.send(id, text, head))) dispatch({ type: "unqueued", back: false });
    else dispatch({ type: "unqueued", back: true });
  });
  const canSend = queued !== null && live?.saved != null;
  useEffect(() => {
    if (canSend) void sendQueued(queued);
  }, [canSend, queued]);

  return {
    ...state,
    head,
    open,
    send: (text: string) => {
      if (live && !live.saved && live.written) {
        dispatch({ type: "queued", text });
        return Promise.resolve(true);
      }
      return write(() => api.send(id, text, head));
    },
    unqueue: () => dispatch({ type: "unqueued", back: true }),
    sendAnyway: (move: Move, how: string) => write(() => api.sendAnyway(id, move.id, how)),
    retry: (move: Move) => write(() => api.retry(id, move.id)),
    continue: () => write(() => api.continue(id, head)),
    again: (turnId: number, how: { text?: string; note?: string }) =>
      write(() => api.again(id, turnId, head, how)),
    undo: (what: string) =>
      move(
        () => api.undo(id, head),
        what === "settings" ? { text: "The change to the story settings is undone." } : null,
        what !== "settings",
      ),
    redo: (what: string) =>
      move(
        () => api.redo(id, head),
        what === "settings" ? { text: "The change to the story settings is back." } : null,
        what !== "settings",
      ),
    chooseVersion: (turnId: number) => move(() => api.chooseVersion(id, turnId, head), null, false),
    openBranch: (branchId: number) => move(() => api.openBranch(id, branchId)),
    renameBranch: (branchId: number, name: string) =>
      move(() => api.renameBranch(id, branchId, name), null, false),
    /** The story after a change that was made elsewhere, such as in a window. */
    changed: (story: Story, text: string) =>
      dispatch({ type: "moved", story, said: { text }, jump: false }),
    stop: () => {
      const { live } = state;
      if (live) void api.stop(id, live.move.id).catch(() => undefined);
    },
    discard: (move: Move) =>
      attempt(async () => {
        await api.discard(id, move.id);
        dispatch({ type: "discarded" });
      }),
    /** Rename the chat or change its model. The model shows at once, before it is saved. */
    change: async (what: StoryChange) => {
      const before = state.story?.model;
      if (what.model) dispatch({ type: "details", story: { model: what.model } });
      try {
        dispatch({
          type: "details",
          story: details(await api.changeStory(id, what)),
        });
      } catch (error) {
        dispatch({ type: "details", story: { model: before } });
        dispatch({ type: "refused", problem: problemOf(error) });
      }
    },
    refreshDetails: () =>
      api.story(id).then(
        (story) => dispatch({ type: "details", story: details(story) }),
        () => undefined, // the last known details stay up
      ),
    flagged: (turnId: number, flag: string | null) =>
      dispatch({ type: "flagged", turnId, flag }),
    renamed: (title: string) => dispatch({ type: "details", story: { title } }),
    firstWordShown: () => {
      const sentAt = state.live?.sentAt;
      if (sentAt != null) firstWordMs.current = performance.now() - sentAt;
    },
    settled: () => {
      reportTiming();
      dispatch({ type: "settled" });
    },
    dismiss: () => dispatch({ type: "dismissed" }),
  };
}
