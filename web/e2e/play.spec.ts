import { writeFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

import { FIRST_REPLY_END, scrollTop, send, start } from "./helpers";

test("with nothing here yet, the way forward is clear", { tag: "@empty" }, async ({ page }) => {
  await page.goto("/#/chats");
  await page.getByRole("link", { name: "Browse worlds" }).click();
  await expect(page.getByRole("heading", { name: "Worlds" })).toBeVisible();
  await expect(page.locator(".world-card")).toHaveCount(2);
});

test("send, stream, reload and carry on", async ({ page }) => {
  await start(page);
  await send(page, "I walk out along the causeway.");
  await expect(page.getByLabel("Your move")).toHaveValue("");
  await expect(page.getByRole("button", { name: "Stop" })).toBeVisible();
  await expect(page.getByText("You do it before you can talk")).toBeVisible();
  // It really is streaming: the start is on the page before the end is.
  await expect(page.getByText(FIRST_REPLY_END)).toHaveCount(0);
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();

  await page.reload();
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  await send(page, "I knock.");
  await expect(page.getByText("whistling")).toHaveCount(0);
  await expect(page.getByText("when you take the other end.")).toBeVisible();

  await page.getByRole("button", { name: "Chat details" }).click();
  await expect(page.getByRole("dialog")).toContainText("Turns2");
});

test("reloading in the middle of a reply joins it again", async ({ page }) => {
  await start(page);
  await send(page, "I wait.");
  await expect(page.getByText("You do it before you can talk")).toBeVisible();
  await page.reload();
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  await expect(page.getByText("You do it before you can talk")).toHaveCount(1);
});

test("the page stays still while a reply is written", async ({ page }) => {
  await page.setViewportSize({ width: 1100, height: 500 });
  await start(page);
  await send(page, "I wait.");
  await expect(page.getByText("You do it before you can talk")).toBeInViewport();
  await page.waitForTimeout(700); // the one scroll to the new turn
  const before = await scrollTop(page);
  await expect(page.getByText(FIRST_REPLY_END)).toHaveCount(1);
  expect(await scrollTop(page)).toBe(before);

  // Scrolled to the bottom, the last line sits clear of the text box.
  await page.locator("main").evaluate((main) => main.scrollTo(0, main.scrollHeight));
  const line = (await page.getByText(FIRST_REPLY_END).boundingBox())!;
  const box = (await page.locator(".composer").boundingBox())!;
  expect(box.y - (line.y + line.height)).toBeGreaterThanOrEqual(12);
});

test("a failed reply keeps the move, and it can be changed", async ({ page }) => {
  await start(page);
  await send(page, "I push the door. [drop]");
  const alert = page.getByRole("alert");
  await expect(alert).toContainText("The model failed partway");
  await expect(page.getByText("You do it before you can talk")).toBeVisible();
  await page.reload();
  await expect(alert).toContainText("The model failed partway");

  await page.getByRole("button", { name: "Change my move" }).click();
  await expect(page.getByLabel("Your move")).toHaveValue("I push the door. [drop]");
  await send(page, "I push the door.");
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  await expect(alert).toHaveCount(0);
});

test("stop, then try again", async ({ page }) => {
  await start(page);
  await send(page, "I listen.");
  await expect(page.getByText("You do it before you can talk")).toBeVisible();
  await page.getByRole("button", { name: "Stop" }).click();
  await expect(page.getByRole("alert")).toContainText("You stopped this reply");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
});

test("a paid model without a key says where the key goes", { tag: "@settings" }, async ({ page }) => {
  await start(page);
  await page.getByRole("button", { name: /Practice model/ }).click();
  await page.getByRole("radio", { name: /DeepSeek/ }).check();
  await expect(page.getByText("config.toml")).toBeVisible();
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByRole("button", { name: /DeepSeek.*needs a key/ })).toBeVisible();

  // Only this chat changed. A new one starts with the default.
  await start(page);
  await expect(page.getByRole("button", { name: /Practice model/ })).toBeVisible();
});

test("text survives when the app can't be reached", async ({ page }) => {
  await start(page);
  await page.route("**/moves", (route) => route.abort());
  await send(page, "I hold on.");
  await expect(page.getByRole("alert")).toContainText("The app isn't running");
  await expect(page.getByLabel("Your move")).toHaveValue("I hold on.");
  await page.unroute("**/moves");
  await page.reload();
  await expect(page.getByLabel("Your move")).toHaveValue("I hold on.");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
});

test("a refused stream is picked up again", async ({ page }) => {
  await start(page);
  let refusals = 0;
  await page.route("**/stream", (route) =>
    refusals++ < 2 ? route.fulfill({ status: 500, body: "{}" }) : route.continue(),
  );
  await send(page, "I wait.");
  await expect(page.getByText("Reconnecting")).toBeVisible();
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
});

test("a second tab catches up instead of overwriting", async ({ page, context }) => {
  await start(page);
  const other = await context.newPage();
  await other.goto(page.url());
  await expect(other.getByLabel("Your move")).toBeVisible();
  await send(page, "First.");
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  await send(other, "Second.");
  await expect(other.getByRole("alert")).toContainText("moved on in another tab");
  await expect(other.getByText(FIRST_REPLY_END)).toBeVisible();
  await expect(other.getByLabel("Your move")).toHaveValue("Second.");
});

test("missing and damaged stories explain themselves", async ({ page }) => {
  await page.goto("/#/story/nope");
  await expect(page.getByRole("alert")).toContainText("This story isn't here");
  const folder = process.env.ENGINE_DATA_DIR ?? "";
  writeFileSync(join(folder, "stories", "broken.story"), "nonsense ".repeat(200));
  await page.getByRole("link", { name: "Go to my chats" }).click();
  await expect(page.getByText("broken.story")).toBeVisible();
  await expect(page.getByText("The file is damaged")).toBeVisible();
});

test("it fits a phone", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 700 });
  await start(page);
  await send(page, "I walk out along the causeway, slowly, watching the water on both sides.");
  await expect(page.getByText(FIRST_REPLY_END)).toHaveCount(1);
  const overflow = () => document.documentElement.scrollWidth - window.innerWidth;
  expect(await page.evaluate(overflow)).toBeLessThanOrEqual(0);
  for (const [path, text] of [
    ["", "Worlds"],
    ["#/world/mystery", "Start a chat"],
    ["#/chats", "My chats"],
    ["#/settings", "Interface size"],
    ["#/guide", "Write your move"],
  ] as const) {
    await page.goto(`/${path}`);
    await expect(page.getByText(text).first()).toBeVisible();
    expect(await page.evaluate(overflow), path).toBeLessThanOrEqual(0);
  }
});

test("a reply can be flagged, with a note or without", async ({ page }) => {
  await start(page);
  await send(page, "I knock.");
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue", exact: true })).toBeEnabled();
  const newest = page.locator(".turn").last();
  await newest.getByRole("button", { name: "Flag this reply" }).click();
  const note = page.getByLabel("What is wrong with this reply?");
  await expect(note).toBeFocused();
  await page.reload(); // one press was enough
  const flagged = newest.getByRole("button", { name: /^Flagged/ });
  await expect(flagged).toBeVisible();
  await expect(page.getByRole("button", { name: "Flag this reply" })).toHaveCount(1); // the opening

  await flagged.click();
  await note.fill("It repeats me.");
  await page.getByRole("button", { name: "Save note" }).click();
  await expect(note).toHaveCount(0);
  await page.reload();
  await flagged.click();
  await expect(note).toHaveValue("It repeats me.");
  await page.getByRole("button", { name: "Remove flag" }).click();
  await expect(newest.getByRole("button", { name: "Flag this reply" })).toBeVisible();
});
