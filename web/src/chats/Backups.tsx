import { useEffect, useState } from "react";

import { api, problemOf, type Backup, type Problem } from "../api";
import { ago } from "../ui/ago";
import { Dialog } from "../ui/Dialog";
import { Notice } from "../ui/Notice";

const WHY: Record<Backup["reason"], string> = {
  played: "While you played",
  upgrade: "Before an upgrade",
  restore: "Before you restored another backup",
  damaged: "Before you restored another backup",
};

/** Earlier copies of a chat. Going back to one is safe, because the chat as it is becomes one too. */
export function BackupsDialog({
  chat,
  onClose,
  onRestored,
}: {
  chat: { id: string; title: string };
  onClose: () => void;
  onRestored: () => void;
}) {
  const [backups, setBackups] = useState<Backup[] | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.backups(chat.id).then(setBackups, (error: unknown) => setProblem(problemOf(error)));
  }, [chat.id]);

  return (
    <Dialog title={`Backups of “${chat.title}”`} onClose={onClose}>
      <p>
        The app makes these while you play, and keeps them on this computer. If you restore one, the
        chat as it is now is saved as a backup first.
      </p>
      {backups?.length === 0 && <p>There are none yet. The first comes with your next turn.</p>}
      {!!backups?.length && (
        <ul className="copies">
          {backups.map((one) => {
            const when = new Date(one.made_at).toLocaleString("en", {
              dateStyle: "medium",
              timeStyle: "short",
            });
            return (
              <li key={one.id}>
                <div>
                  <strong>{when}</strong>
                  <p className="meta">
                    {WHY[one.reason]}, {one.turn_count === 1 ? "1 turn" : `${one.turn_count} turns`},{" "}
                    {ago(one.made_at).toLowerCase()}
                  </p>
                  <p className="last-line">{one.last_line}</p>
                </div>
                <button
                  type="button"
                  className="link"
                  aria-label={`Restore the backup from ${when}`}
                  disabled={busy}
                  onClick={() => {
                    setBusy(true);
                    setProblem(null);
                    api.restoreBackup(chat.id, one.id).then(onRestored, (error: unknown) => {
                      setProblem(problemOf(error));
                      setBusy(false);
                    });
                  }}
                >
                  Restore
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {problem && <Notice problem={problem} />}
      <div className="dialog-actions">
        <button type="button" className="button quiet" onClick={onClose}>
          Close
        </button>
      </div>
    </Dialog>
  );
}
