import { expect, test } from "@playwright/test";

import { FIRST_REPLY_END, send, start, startNamed } from "./helpers";

test("a world card opens its details, and a chat starts from there", async ({ page }) => {
  await page.goto("/");
  const card = page.locator(".world-card", { hasText: "The Last Lot" });
  await expect(card.locator(".tags li")).toHaveText([
    "Mystery",
    "Drama",
    "Modern",
    "Slow burn",
    "Locked room",
    "Unreliable people",
  ]);
  await expect(card.getByRole("button")).toHaveCount(0);
  await card.click();
  for (const name of ["About this world", "Characters", "Tone", "Content notes"])
    await expect(page.getByRole("heading", { name })).toBeVisible();
  await page.getByRole("button", { name: "Start a chat" }).click();
  await expect(page.getByLabel("Your move")).toBeVisible();
  const title = await page.getByRole("heading", { level: 1 }).innerText();
  await page.goBack();
  await expect(page.locator(".chat-row").filter({ hasText: title })).toBeVisible();
});

test("search opens from an icon and narrows the list", async ({ page }) => {
  await startNamed(page, "Quince and thunder", "mystery");
  await page.goto("/");
  await page.getByRole("button", { name: "Search worlds" }).click();
  for (const words of ["last lot", "level nine", "auctioneer"]) {
    await page.getByRole("searchbox").fill(words);
    await expect(page.locator(".world-card")).toHaveCount(1);
  }
  await page.getByRole("searchbox").fill("zzz");
  await expect(page.getByText("No worlds match “zzz”.")).toBeVisible();
  await page.getByRole("button", { name: "Close search" }).click();
  await expect(page.locator(".world-card")).toHaveCount(4);

  await page.goto("/#/chats");
  await page.getByRole("button", { name: "Search chats" }).click();
  await page.getByRole("searchbox").fill("quince");
  await expect(page.locator(".chat-row")).toHaveCount(1);
  await page.getByRole("searchbox").fill("quince last lot");
  await expect(page.locator(".chat-row")).toHaveCount(1);
  await page.getByRole("searchbox").fill("quince guild");
  await expect(page.locator(".chat-row")).toHaveCount(0);
});

test("a chat can be renamed from the list and from the chat", async ({ page }) => {
  await startNamed(page, "Before renaming");
  await page.goto("/#/chats");
  await page.getByRole("button", { name: "Options for Before renaming" }).click();
  await page.getByRole("button", { name: "Rename" }).click();
  await page.getByRole("button", { name: "Suggest a name" }).click();
  await expect(page.getByLabel("Chat name")).not.toHaveValue("Before renaming");
  await page.getByLabel("Chat name").fill("After renaming");
  await page.getByLabel("Chat name").press("Enter");
  await page.locator(".chat-row").getByRole("link", { name: "After renaming" }).click();

  await page.getByRole("button", { name: "Chat details" }).click();
  await page.getByRole("button", { name: "Rename" }).click();
  await page.getByLabel("Chat name").fill("Once more");
  await page.getByRole("dialog").getByRole("button", { name: "Rename" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Once more" })).toBeVisible();
  await expect(page.locator(".recent").getByText("Once more")).toBeVisible();
});

test("a deleted chat waits in the trash until it is restored or removed", async ({ page }) => {
  const id = await startNamed(page, "Short-lived");
  await page.reload();
  await page.getByRole("button", { name: "Chat details" }).click();
  await page.getByRole("button", { name: "Delete chat" }).click();
  await expect(page.getByRole("dialog")).toContainText("Delete “Short-lived”?");
  await page.getByRole("button", { name: "Keep it" }).click();
  await page.getByRole("button", { name: "Delete chat" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete chat" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "My chats" })).toBeVisible();
  await expect(page.getByText("Short-lived")).toHaveCount(0);
  expect((await page.request.get(`/api/stories/${id}`)).status()).toBe(404);

  await page.getByRole("link", { name: "Trash" }).click();
  const gone = page.locator(".copies li").filter({ hasText: "Short-lived" });
  await expect(gone).toContainText("30 days left");
  await page.getByRole("button", { name: "Restore Short-lived" }).click();
  await expect(gone).toHaveCount(0);
  await page.getByRole("link", { name: "Back to My chats" }).click();
  await expect(page.locator(".chat-row").filter({ hasText: "Short-lived" })).toBeVisible();

  await page.request.delete(`/api/stories/${id}`);
  await page.goto("/#/trash");
  await page.getByRole("button", { name: "Remove Short-lived for good" }).click();
  await expect(page.getByRole("dialog")).toContainText("You can’t undo it");
  await page.getByRole("dialog").getByRole("button", { name: "Remove for good" }).click();
  await expect(gone).toHaveCount(0);
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("a backup brings back how the chat was", async ({ page }) => {
  const id = await startNamed(page, "Back and forth");
  await page.reload();
  await send(page, "I wait.");
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  // The turn counts once it is saved, which is when its backup is made.
  const backups = async () =>
    (await (await page.request.get(`/api/stories/${id}/backups`)).json()).length;
  await expect.poll(backups).toBe(1);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.locator(".move")).toHaveCount(0);

  await page.getByRole("button", { name: "Chat details" }).click();
  await page.getByRole("button", { name: "Backups" }).click();
  await expect(page.locator(".copies li")).toHaveCount(1);
  await expect(page.locator(".copies li")).toContainText("While you played, 1 turn");
  await page.getByRole("button", { name: /^Restore the backup/ }).click();
  await expect(page.locator(".move")).toContainText("I wait.");
  await page.goto("/#/chats");
  await page.getByRole("button", { name: "Options for Back and forth" }).click();
  await page.getByRole("button", { name: "Backups" }).click();
  await expect(page.locator(".copies li")).toHaveCount(2);
  await expect(page.locator(".copies li").first()).toContainText("Before you restored");
});

test("sizes, font, colors and the sidebar are remembered", async ({ page }) => {
  await start(page);
  const chat = page.url();
  const look = () =>
    page.evaluate(() => {
      const reply = getComputedStyle(document.querySelector(".reply")!);
      return {
        root: getComputedStyle(document.documentElement).fontSize,
        scheme: getComputedStyle(document.documentElement).colorScheme,
        size: reply.fontSize,
        serif: reply.fontFamily.includes("Serif"),
        sidebar: document.querySelector(".sidebar")!.getBoundingClientRect().width,
      };
    });
  expect(await look()).toMatchObject({ root: "16px", size: "18px", serif: true, sidebar: 264 });

  await page.goto("/#/settings");
  await page.getByLabel("Story text size").fill("22");
  await page.getByLabel("Interface size").fill("125");
  await page.getByText("Sans serif", { exact: true }).click();
  await page.getByText("Dark", { exact: true }).click();
  await page.getByRole("button", { name: "Collapse sidebar" }).click();
  await page.goto(chat);
  await page.reload();
  await expect(page.locator(".reply").first()).toBeVisible();
  // The two sizes are separate: a bigger interface leaves the story text alone.
  expect(await look()).toEqual({
    root: "20px",
    scheme: "dark",
    size: "22px",
    serif: false,
    sidebar: 75,
  });
  await page.getByRole("button", { name: "Expand sidebar" }).click();
  await expect(page.getByText("Recent")).toBeVisible();
});

test("status windows are panels", async ({ page }) => {
  await start(page);
  await expect(page.locator(".panel")).toHaveText(/Level: 9,999/);
  await expect(page.locator(".panel")).not.toContainText("[");
  // Paragraphs have a gap between them.
  const [first, second] = await page.locator(".reply > p").all();
  const one = (await first!.boundingBox())!;
  expect((await second!.boundingBox())!.y - one.y - one.height).toBeGreaterThan(8);
});

test("every icon button has a name and shows it on hover", async ({ page }) => {
  await start(page);
  await send(page, "I wait.");
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  for (const path of [page.url(), "/#/chats", "/"]) {
    await page.goto(path);
    // Loading it whole leaves no older list on the page that could still change under the pointer.
    const listed = page.waitForResponse("**/api/stories");
    await page.reload();
    await listed;
    await expect(page.locator(".icon-button:visible").first()).toBeVisible();
    for (const button of await page.locator(".icon-button:visible").all()) {
      await button.hover({ force: true });
      // Read together, because chats that other tests start can move this list at any moment.
      const [name, tip] = await button.evaluate((el) => [
        el.getAttribute("aria-label"),
        getComputedStyle(el, "::after").content,
      ]);
      expect(name).toBeTruthy();
      expect(tip).toBe(`"${name}"`);
    }
  }
});

test("everything works from the keyboard on the way into a chat", async ({ page }) => {
  await page.goto("/");
  await page.locator(".world-card", { hasText: "The Last Lot" }).focus();
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Start a chat" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Your move")).toBeFocused();
});

test("on a phone, tabs lead between pages and a chat has a way back", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 780 });
  await start(page);
  await expect(page.getByRole("link", { name: "Worlds" })).toBeHidden();
  await page.getByRole("link", { name: "My chats" }).click();
  await page.getByRole("link", { name: "Worlds" }).click();
  await expect(page.locator(".world-card")).toHaveCount(4);
});

test("choosing a model by keyboard never sends the draft", async ({ page }) => {
  await start(page);
  await page.getByLabel("Your move").fill("half a thought");
  const model = page.getByRole("button", { name: /Practice model/ });
  await model.focus();
  await page.keyboard.press("Enter");
  await page.getByRole("radio", { name: /Practice model/ }).focus();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await page.waitForTimeout(300);
  await expect(page.getByLabel("Your move")).toHaveValue("half a thought");
  await expect(page.locator(".move")).toHaveCount(0);
});

test("closing a window gives the focus back", async ({ page }) => {
  await startNamed(page, "Focus and return");
  await page.getByRole("button", { name: "Chat details" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Chat details" })).toBeFocused();

  await page.goto("/#/chats");
  const options = page.getByRole("button", { name: "Options for Focus and return" });
  await options.click();
  await page.getByRole("button", { name: "Delete" }).click();
  await page.keyboard.press("Escape");
  await expect(options).toBeFocused();
});

test("a slow load never undoes a newer choice", { tag: "@settings" }, async ({ page }) => {
  await page.goto("/#/settings");
  await expect(page.getByRole("radio", { name: /Practice model/ })).toBeChecked();
  await page.route("**/api/stories", async (route) => {
    await new Promise((done) => setTimeout(done, 800));
    await route.continue();
  });
  await page.getByRole("button", { name: "Check again" }).click();
  await page.getByRole("radio", { name: /DeepSeek/ }).check();
  await page.waitForTimeout(1200);
  await expect(page.getByRole("radio", { name: /DeepSeek/ })).toBeChecked();
  await page.getByRole("radio", { name: /Practice model/ }).check();
});
