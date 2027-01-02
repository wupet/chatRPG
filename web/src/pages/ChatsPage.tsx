import { useState } from "react";

import { ChatList } from "../chats/ChatList";
import { to } from "../routes";
import { useShelf } from "../shelf";
import { matches } from "../ui/match";
import { Search } from "../ui/Search";
import { Loading, Page, TryAgain } from "./Page";

export function ChatsPage() {
  const { stories, problem, reload } = useShelf();
  const [search, setSearch] = useState("");
  const found = stories?.filter((chat) => matches(search, [chat.title, chat.world])) ?? [];
  return (
    <Page>
      <header className="page-head">
        <h1>My chats</h1>
        {!!stories?.length && <Search label="Search chats" value={search} onChange={setSearch} />}
      </header>
      {problem && !stories && <TryAgain problem={problem} onRetry={() => void reload()} />}
      {!stories && !problem && <Loading what="Loading chats" />}
      {stories?.length === 0 && (
        <div className="empty">
          <p>You haven’t started a chat yet. Choose a world to begin.</p>
          <a className="button" href={to.worlds}>
            Browse worlds
          </a>
        </div>
      )}
      {!!stories?.length && found.length === 0 && (
        <p role="status">No chats match “{search.trim()}”.</p>
      )}
      <ChatList chats={found} />
      {stories && (
        <p className="meta">
          <a className="link" href={to.trash}>
            Trash
          </a>{" "}
          holds chats you deleted in the last 30 days.
        </p>
      )}
    </Page>
  );
}
