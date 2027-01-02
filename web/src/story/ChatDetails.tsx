import { useEffect, useState } from "react";

import type { Story } from "../api";
import { BackupsDialog } from "../chats/Backups";
import { DeleteDialog, RenameDialog } from "../chats/dialogs";
import { to } from "../routes";
import { useShelf } from "../shelf";
import { Dialog } from "../ui/Dialog";
import { Icon } from "../ui/icons";
import { KeyHelp, ModelChoice } from "../ui/models";
import { dollars } from "../ui/money";
import { setPreferences, TEXT, usePreferences } from "../ui/preferences";
import { Range } from "../ui/Range";

export function ChatDetails({
  story,
  turnCount,
  refresh,
  onRenamed,
  onClose,
}: {
  story: Story;
  turnCount: number;
  refresh: () => Promise<void>;
  onRenamed: (title: string) => void;
  onClose: () => void;
}) {
  const { settings, reload } = useShelf();
  const { text } = usePreferences();
  const [open, setOpen] = useState<"rename" | "backups" | "delete" | null>(null);
  useEffect(() => void refresh(), []); // eslint-disable-line react-hooks/exhaustive-deps

  if (open === "rename")
    return (
      <RenameDialog
        chat={story}
        onClose={() => setOpen(null)}
        onDone={(title) => {
          onRenamed(title);
          setOpen(null);
          void reload();
        }}
      />
    );
  if (open === "backups")
    return (
      <BackupsDialog
        chat={story}
        onClose={() => setOpen(null)}
        onRestored={() => window.location.reload()}
      />
    );
  if (open === "delete")
    return (
      <DeleteDialog
        chat={story}
        onClose={() => setOpen(null)}
        onDone={() => window.location.replace(to.chats)}
      />
    );

  const started = new Date(story.started).toLocaleDateString("en", {
    dateStyle: "medium",
  });
  const model = settings?.models.find((one) => one.id === story.model)?.label ?? story.model;
  return (
    <Dialog title={story.title} onClose={onClose}>
      <dl className="pairs">
        <dt>World</dt>
        <dd>
          {story.world_id ? (
            <a className="link" href={to.world(story.world_id)}>
              {story.world}
            </a>
          ) : (
            story.world
          )}
        </dd>
        <dt>Started</dt>
        <dd>{started}</dd>
        <dt>Turns</dt>
        <dd>{turnCount}</dd>
        <dt>Model</dt>
        <dd>{model}</dd>
        <dt>Spent</dt>
        <dd>{dollars(story.spent_usd)}</dd>
      </dl>
      <Range
        label="Text size"
        value={text}
        shown={`${text} px`}
        limits={TEXT}
        step={1}
        onChange={(size) => setPreferences({ text: size })}
      />
      <div className="detail-actions">
        <button type="button" className="chip" onClick={() => setOpen("rename")}>
          <Icon name="edit" />
          Rename
        </button>
        <button type="button" className="chip" onClick={() => setOpen("backups")}>
          <Icon name="copies" />
          Backups
        </button>
        <button type="button" className="chip is-danger" onClick={() => setOpen("delete")}>
          <Icon name="trash" />
          Delete chat
        </button>
        <button type="button" className="button" onClick={onClose}>
          Done
        </button>
      </div>
    </Dialog>
  );
}

/** The model's name below the text box, and the list it opens. */
export function ChatModel({ model, onChoose }: { model: string; onChoose: (id: string) => void }) {
  const { settings, reload } = useShelf();
  const [open, setOpen] = useState(false);
  const chosen = settings?.models.find((one) => one.id === model);
  const keyNeeded = chosen?.needs_key && settings?.key_status !== "ready";
  return (
    <>
      <button
        type="button"
        className="chip"
        onClick={() => {
          setOpen(true);
          void reload(); // the key file may have changed
        }}
      >
        <span className="visually-hidden">Model: </span>
        <span className="chip-text">{chosen?.label ?? model}</span>
        {keyNeeded && <span className="needs-key">needs a key</span>}
        <Icon name="down" />
      </button>
      {open && <ModelDialog model={model} onChoose={onChoose} onClose={() => setOpen(false)} />}
    </>
  );
}

export function ModelDialog({
  model,
  onChoose,
  onClose,
}: {
  model: string;
  onChoose: (id: string) => void;
  onClose: () => void;
}) {
  const { settings, reload } = useShelf();
  return (
    <Dialog title="Model for this chat" onClose={onClose}>
      {settings && (
        <>
          <ModelChoice settings={settings} chosen={model} onChoose={onChoose} />
          <KeyHelp settings={settings} onCheck={() => void reload()} />
        </>
      )}
      <div className="dialog-actions">
        <button type="button" className="button" onClick={onClose}>
          Done
        </button>
      </div>
    </Dialog>
  );
}
