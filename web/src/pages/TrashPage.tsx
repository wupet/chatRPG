import { useCallback, useEffect, useState } from "react";

import { api, problemOf, type Problem, type Trashed } from "../api";
import { to } from "../routes";
import { useShelf } from "../shelf";
import { Dialog } from "../ui/Dialog";
import { Notice } from "../ui/Notice";
import { Loading, Page, TryAgain } from "./Page";

/** Deleted chats. Each can come back until its time is up or the player removes it. */
export function TrashPage() {
  const { reload } = useShelf();
  const [chats, setChats] = useState<Trashed[] | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [removing, setRemoving] = useState<Trashed | "all" | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(
    () => api.trash().then(setChats, (error: unknown) => setProblem(problemOf(error))),
    [],
  );
  useEffect(() => void load(), [load]);

  async function run(task: () => Promise<void>) {
    setBusy(true);
    setProblem(null);
    try {
      await task();
    } catch (error) {
      setProblem(problemOf(error));
    }
    setRemoving(null);
    await Promise.all([load(), reload()]);
    setBusy(false);
  }

  return (
    <Page>
      <header className="page-head">
        <h1>Trash</h1>
        {!!chats?.length && (
          <button type="button" className="button quiet" onClick={() => setRemoving("all")}>
            Empty trash
          </button>
        )}
      </header>
      <p className="meta">
        Deleted chats stay here for 30 days and are then removed for good. Until then, all of a
        chat’s text is still on this computer.{" "}
        <a className="link" href={to.chats}>
          Back to My chats
        </a>
      </p>
      {!chats && problem && <TryAgain problem={problem} onRetry={() => void run(load)} />}
      {!chats && !problem && <Loading what="Loading the trash" />}
      {chats && problem && <Notice problem={problem} />}
      {chats?.length === 0 && <p>The trash is empty.</p>}
      {!!chats?.length && (
        <ul className="copies">
          {chats.map((chat) => (
            <li key={chat.id}>
              <div>
                <strong>{chat.title}</strong>
                <p className="meta">
                  {[
                    chat.world !== chat.title && chat.world,
                    chat.turn_count === 1 ? "1 turn" : `${chat.turn_count} turns`,
                    chat.days_left === 1 ? "1 day left" : `${chat.days_left} days left`,
                  ]
                    .filter(Boolean)
                    .join(", ")}
                </p>
                <p className="last-line">{chat.last_line}</p>
              </div>
              <div className="persona-tools">
                <button
                  type="button"
                  className="link"
                  aria-label={`Restore ${chat.title}`}
                  disabled={busy}
                  onClick={() => void run(() => api.undelete(chat.id))}
                >
                  Restore
                </button>
                <button
                  type="button"
                  className="link"
                  aria-label={`Remove ${chat.title} for good`}
                  disabled={busy}
                  onClick={() => setRemoving(chat)}
                >
                  Remove
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {removing && (
        <Dialog
          title={removing === "all" ? "Empty the trash?" : `Remove “${removing.title}” for good?`}
          onClose={() => setRemoving(null)}
        >
          <p>
            This removes {removing === "all" ? "every chat in the trash" : "the chat"} with all
            backups, flags, and logged prompts and replies. You can’t undo it. What it cost still
            counts in your spending.
          </p>
          <div className="dialog-actions">
            <button type="button" className="button quiet" onClick={() => setRemoving(null)}>
              Cancel
            </button>
            <button
              type="button"
              className="button danger"
              disabled={busy}
              onClick={() =>
                void run(() =>
                  removing === "all" ? api.emptyTrash() : api.removeForGood(removing.id),
                )
              }
            >
              Remove for good
            </button>
          </div>
        </Dialog>
      )}
    </Page>
  );
}
