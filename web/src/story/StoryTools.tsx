import { useEffect, useState } from "react";

import { api, problemOf, type Branch, type Options, type Problem, type Story } from "../api";
import { Dialog } from "../ui/Dialog";
import { Icon } from "../ui/icons";
import { Notice } from "../ui/Notice";
import { StorySettingsForm } from "./StorySettingsForm";

const turns = (count: number) => (count === 1 ? "1 turn" : `${count} turns`);

function describe(branch: Branch): string {
  if (branch.splits_after === null) return `${turns(branch.turn_count)}, open now`;
  const where =
    branch.splits_after === 0
      ? "splits off at the opening"
      : `splits off after turn ${branch.splits_after}`;
  return `${turns(branch.turn_count)}, ${where}`;
}

/** The current branch in the header, and the list it opens. */
export function Branches({
  story,
  busy,
  onOpen,
  onRename,
}: {
  story: Story;
  busy: boolean;
  onOpen: (id: number) => Promise<boolean>;
  onRename: (id: number, name: string) => Promise<boolean>;
}) {
  const [open, setOpen] = useState(false);
  const [renaming, setRenaming] = useState<{ id: number; name: string } | null>(null);
  const current = story.branches.find((branch) => branch.id === story.branch_id);
  if (story.branches.length < 2 || !current) return null;
  return (
    <>
      <button
        type="button"
        className="chip branch-chip"
        aria-label={`Branch: ${current.name}`}
        disabled={busy}
        onClick={() => setOpen(true)}
      >
        <Icon name="branch" />
        <span className="chip-text">{current.name}</span>
      </button>
      {open && (
        <Dialog title="Branches" onClose={() => setOpen(false)}>
          <p className="meta">Each one is a whole story of its own. Switching changes nothing.</p>
          <ul className="branches">
            {story.branches.map((branch) =>
              renaming?.id === branch.id ? (
                <li key={branch.id}>
                  <form
                    className="add-label"
                    onSubmit={(event) => {
                      event.preventDefault();
                      if (!renaming.name.trim()) return;
                      void onRename(branch.id, renaming.name).then(() => setRenaming(null));
                    }}
                  >
                    <input
                      className="field"
                      aria-label="Branch name"
                      autoFocus
                      maxLength={60}
                      value={renaming.name}
                      onChange={(event) => setRenaming({ ...renaming, name: event.target.value })}
                    />
                    <button type="submit" className="button">
                      Save
                    </button>
                  </form>
                </li>
              ) : (
                <li key={branch.id}>
                  <button
                    type="button"
                    className="branch"
                    aria-current={branch.id === current.id || undefined}
                    onClick={() => {
                      setOpen(false);
                      if (branch.id !== current.id) void onOpen(branch.id);
                    }}
                  >
                    <strong>{branch.name}</strong>
                    <span className="meta">{describe(branch)}</span>
                    <span className="last-line">{branch.last_line}</span>
                  </button>
                  <button
                    type="button"
                    className="link"
                    aria-label={`Rename ${branch.name}`}
                    onClick={() => setRenaming({ id: branch.id, name: branch.name })}
                  >
                    Rename
                  </button>
                </li>
              ),
            )}
          </ul>
        </Dialog>
      )}
    </>
  );
}

export function StorySettingsDialog({
  story,
  head,
  onSaved,
  onClose,
}: {
  story: Story;
  head: number;
  onSaved: (story: Story) => void;
  onClose: () => void;
}) {
  const [value, setValue] = useState(story.settings);
  const [options, setOptions] = useState<Options | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.options().then(setOptions, (error: unknown) => setProblem(problemOf(error)));
  }, []);

  const changed = JSON.stringify(value) !== JSON.stringify(story.settings);
  return (
    <Dialog title="Story settings" shape="wide" onClose={onClose}>
      <p className="meta">
        They count from the next reply, in this chat only. Undo takes a change back.
      </p>
      {options && (
        <StorySettingsForm
          value={value}
          choices={story.choices}
          options={options}
          onChange={setValue}
        />
      )}
      {problem && <Notice problem={problem} />}
      <div className="dialog-actions sticky">
        <button type="button" className="button quiet" onClick={onClose}>
          Cancel
        </button>
        <button
          type="button"
          className="button"
          disabled={!changed || busy}
          onClick={() => {
            setBusy(true);
            setProblem(null);
            api.changeStorySettings(story.id, value, head).then(onSaved, (error: unknown) => {
              setProblem(problemOf(error));
              setBusy(false);
            });
          }}
        >
          Save changes
        </button>
      </div>
    </Dialog>
  );
}
