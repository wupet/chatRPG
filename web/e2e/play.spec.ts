import { writeFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test, type Page } from "@playwright/test";

const FIRST_REPLY_END = "stops, and does not cross back.";

async function start(page: Page, world = "The Drowned Bell") {
  await page.goto("/");
  await page.getByRole("button", { name: `Start ${world}` }).click();
  await expect(page.getByLabel("Your move")).toBeVisible();
}

async function send(page: Page, text: string) {
  await page.getByLabel("Your move").fill(text);
  await page.getByLabel("Your move").press("Enter");
}

test("an empty library offers both worlds", { tag: "@empty" }, async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Choose where to begin" })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Start / })).toHaveCount(2);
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

  await page.getByRole("link", { name: "Stories" }).click();
  await expect(page.getByRole("heading", { name: "Pick up where you left off" })).toBeVisible();
  await expect(page.getByText("2 turns").first()).toBeVisible();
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
  const before = await page.evaluate(() => window.scrollY);
  await expect(page.getByText(FIRST_REPLY_END)).toHaveCount(1);
  expect(await page.evaluate(() => window.scrollY)).toBe(before);
  await page.getByRole("button", { name: "More below" }).click();
  await expect(page.getByText(FIRST_REPLY_END)).toBeInViewport();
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
  await page.getByRole("button", { name: "Practice model" }).click();
  await page.getByRole("radio", { name: /DeepSeek/ }).check();
  await expect(page.getByText("config.toml")).toBeVisible();
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByRole("button", { name: /DeepSeek.*needs a key/ })).toBeVisible();
  await page.request.patch("/api/settings", { data: { narrator: "practice" } });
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
  await page.getByRole("link", { name: "Back to your stories" }).click();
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
  await page.goto("/");
  await expect(page.getByText("Pick up where you left off")).toBeVisible();
  expect(await page.evaluate(overflow)).toBeLessThanOrEqual(0);
});
