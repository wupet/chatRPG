/** The unsent text of each chat. It stays in this browser until it is sent or its chat is deleted. */

const key = (chat: string) => `draft:${chat}`;
const CHANNEL = "deleted-chats";

export const readDraft = (chat: string) => localStorage.getItem(key(chat)) ?? "";

export function saveDraft(chat: string, text: string) {
  if (text) localStorage.setItem(key(chat), text);
  else localStorage.removeItem(key(chat));
}

/** Forget the text here, and tell every other open tab to forget its copy too. */
export function forgetDraft(chat: string) {
  saveDraft(chat, "");
  const channel = new BroadcastChannel(CHANNEL);
  channel.postMessage(chat);
  channel.close();
}

/** Runs `gone` once another tab has deleted this chat. */
export function onDeleted(chat: string, gone: () => void) {
  const channel = new BroadcastChannel(CHANNEL);
  channel.onmessage = (event: MessageEvent<unknown>) => {
    if (event.data === chat) gone();
  };
  return () => channel.close();
}
