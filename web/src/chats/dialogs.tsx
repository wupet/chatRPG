import { useState } from "react";

import { api, problemOf, type Problem } from "../api";
import { Dialog } from "../ui/Dialog";
import { Notice } from "../ui/Notice";

interface Chat {
  id: string;
  title: string;
  world_id: string | null;
}
interface Props {
  chat: Chat;
  onClose: () => void;
  onDone: (title: string) => void;
}

export function RenameDialog({ chat, onClose, onDone }: Props) {
  const [title, setTitle] = useState(chat.title);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(task: () => Promise<void>) {
    setBusy(true);
    setProblem(null);
    try {
      await task();
    } catch (error) {
      setProblem(problemOf(error));
    }
    setBusy(false);
  }

  return (
    <Dialog title="Rename chat" onClose={onClose}>
      <form
        style={{ display: "contents" }}
        onSubmit={(event) => {
          event.preventDefault();
          void run(async () => {
            onDone((await api.changeStory(chat.id, { title })).title);
          });
        }}
      >
        <input
          className="field"
          aria-label="Chat name"
          autoFocus
          maxLength={80}
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          onFocus={(event) => event.target.select()}
        />
        {problem && <Notice problem={problem} />}
        <div className="dialog-actions">
          {chat.world_id !== null && (
            <button
              type="button"
              className="link suggest"
              disabled={busy}
              onClick={() =>
                void run(async () => setTitle((await api.suggestName(chat.id)).name))
              }
            >
              Suggest a name
            </button>
          )}
          <button type="button" className="button quiet" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="button" disabled={busy || !title.trim()}>
            Rename
          </button>
        </div>
      </form>
    </Dialog>
  );
}

export function DeleteDialog({ chat, onClose, onDone }: Props) {
  const [problem, setProblem] = useState<Problem | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Dialog title={`Delete “${chat.title}”?`} onClose={onClose}>
      <p>
        This deletes the whole chat, along with the logged prompts and replies. You can’t undo it.
        What it cost still counts in your spending.
      </p>
      {problem && <Notice problem={problem} />}
      <div className="dialog-actions">
        <button type="button" className="button quiet" onClick={onClose}>
          Keep it
        </button>
        <button
          type="button"
          className="button danger"
          disabled={busy}
          onClick={() => {
            setBusy(true);
            api.deleteStory(chat.id).then(
              () => {
                localStorage.removeItem(`draft:${chat.id}`);
                onDone(chat.title);
              },
              (error: unknown) => {
                setProblem(problemOf(error));
                setBusy(false);
              },
            );
          }}
        >
          Delete chat
        </button>
      </div>
    </Dialog>
  );
}
