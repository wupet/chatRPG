import { useState } from "react";

import type { StorySummary } from "../api";
import { to } from "../routes";
import { useShelf } from "../shelf";
import { ago } from "../ui/ago";
import { Cover } from "../ui/Cover";
import { Menu, type MenuItem } from "../ui/Menu";
import { BackupsDialog } from "./Backups";
import { DeleteDialog, RenameDialog } from "./dialogs";

const turns = (count: number) =>
  count === 0 ? "Not started yet" : count === 1 ? "1 turn" : `${count} turns`;

/** `inWorld` leaves out what the page around it already says. */
export function ChatList({ chats, inWorld }: { chats: StorySummary[]; inWorld?: boolean }) {
  const { reload } = useShelf();
  const [open, setOpen] = useState<{
    what: "rename" | "delete" | "backups";
    chat: StorySummary;
  } | null>(null);
  const close = () => setOpen(null);
  const done = () => {
    close();
    void reload();
  };
  const Window = open?.what === "rename" ? RenameDialog : DeleteDialog;

  return (
    <>
      <ul className="chat-list">
        {chats.map((chat) => {
          const remove: MenuItem = {
            icon: "trash",
            label: "Delete",
            danger: true,
            onSelect: () => setOpen({ what: "delete", chat }),
          };
          const rename: MenuItem = {
            icon: "edit",
            label: "Rename",
            onSelect: () => setOpen({ what: "rename", chat }),
          };
          const backups: MenuItem = {
            icon: "copies",
            label: "Backups",
            onSelect: () => setOpen({ what: "backups", chat }),
          };
          return (
            <li key={chat.id} className="chat-row">
              <Cover cover={chat.cover} />
              {chat.problem ? (
                <div>
                  <h2>{chat.title}.story</h2>
                  <p>
                    {chat.problem.title}. {chat.problem.help}
                  </p>
                </div>
              ) : (
                <div className="chat-row-text">
                  <h2>
                    <a href={to.story(chat.id)}>{chat.title}</a>
                  </h2>
                  <p className="last-line">{chat.last_line}</p>
                  <p className="meta">
                    {[
                      !inWorld && chat.world !== chat.title && chat.world,
                      turns(chat.turn_count),
                      ago(chat.last_opened),
                    ]
                      .filter(Boolean)
                      .join(", ")}
                  </p>
                </div>
              )}
              <Menu
                label={`Options for ${chat.title}`}
                items={chat.problem ? [backups, remove] : [rename, backups, remove]}
              />
            </li>
          );
        })}
      </ul>
      {open &&
        (open.what === "backups" ? (
          <BackupsDialog chat={open.chat} onClose={close} onRestored={done} />
        ) : (
          <Window chat={open.chat} onClose={close} onDone={done} />
        ))}
    </>
  );
}
