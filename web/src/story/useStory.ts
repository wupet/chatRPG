import { useCallback, useEffect, useReducer, useRef } from "react";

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
  connected: boolean;
  /** When Send was pressed on this page, for timing. */
  sentAt: number | null;
}

interface State {
  story: Story | null;
  live: Live | null;
  /** Why the story couldn't be opened. */
  blocked: Problem | null;
  /** A problem to mention while the story stays readable. */
  notice: Problem | null;
  busy: boolean;
}

type Action =
  | { type: "opened"; story: Story; notice?: Problem }
  | { type: "blocked"; problem: Problem }
  | { type: "asked" }
  | { type: "refused"; problem: Problem }
  | { type: "started"; move: Move; sentAt: number }
  | { type: "stream"; moveId: number; event: StreamEvent }
  | { type: "connection"; connected: boolean }
  | { type: "settled" }
  | { type: "discarded" }
  | { type: "details"; story: Partial<Story> }
  | { type: "dismissed" };

const follow = (move: Move, sentAt: number | null): Live => ({
  move,
  text: "",
  alreadySeen: 0,
  saved: null,
  connected: true,
  sentAt,
});

/** Move a saved reply from the live area into the story. */
function settle(state: State): State {
  const { story, live } = state;
  if (!story || !live?.saved) return state;
  return { ...state, live: null, story: { ...story, turns: [...story.turns, live.saved] } };
}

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
        busy: false,
      };
    }
    case "blocked":
      return { ...state, blocked: action.problem, busy: false };
    case "asked":
      return { ...state, busy: true, notice: null };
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
          return { ...state, live: { ...live, connected: true, text: live.text + event.text } };
        case "saved":
          return { ...state, live: { ...live, saved: event.turn, text: event.turn.reply } };
        case "stopped":
          return { ...state, live: null, story: { ...story, open_move: event.move } };
      }
      return state;
    }
    case "connection":
      return state.live ? { ...state, live: { ...state.live, connected: action.connected } } : state;
    case "settled":
      return settle(state);
    case "discarded":
      return state.story
        ? { ...state, busy: false, story: { ...state.story, open_move: null } }
        : state;
    case "details": {
      // Everything about the chat except its turns, which this page is already following.
      const { story } = state;
      return story ? { ...state, busy: false, story: { ...story, ...action.story } } : state;
    }
    case "dismissed":
      return { ...state, notice: null };
  }
}

const details = ({ title, model, spent_usd }: Story) => ({ title, model, spent_usd });

const OUT_OF_DATE = ["story_moved_on", "move_unfinished", "move_not_found"];

export function useStory(id: string) {
  const [state, dispatch] = useReducer(reduce, {
    story: null,
    live: null,
    blocked: null,
    notice: null,
    busy: false,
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

  return {
    ...state,
    open,
    send: (text: string) =>
      attempt(async () => {
        const last = state.live?.saved ?? state.story?.turns.at(-1);
        if (!last) return;
        const sentAt = performance.now();
        dispatch({ type: "started", move: await api.send(id, text, last.id), sentAt });
      }),
    retry: (move: Move) =>
      attempt(async () => {
        const sentAt = performance.now();
        dispatch({ type: "started", move: await api.retry(id, move.id), sentAt });
      }),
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
        dispatch({ type: "details", story: details(await api.changeStory(id, what)) });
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
