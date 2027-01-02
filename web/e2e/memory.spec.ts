import { expect, test, type Page } from "@playwright/test";

import { FIRST_REPLY_END, send, start } from "./helpers";

const KEY = "Brisa Fenn keeps a spare key behind the clock.";
const button = (page: Page, name: string | RegExp) => page.getByRole("button", { name });

async function learned(page: Page) {
  await start(page);
  await send(page, "I ask about the key. [learn]");
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  await expect(button(page, "Continue")).toBeEnabled();
}

test("a name opens its card, and a fact leads to its turn", async ({ page }) => {
  await learned(page);
  const name = page.locator(".turn .name", { hasText: "Brisa" }).first();
  await name.click();
  const card = page.getByRole("dialog", { name: "Brisa Fenn" });
  await expect(card).toContainText("First met in the opening");
  await expect(card).toContainText(KEY);
  await card.getByRole("button", { name: "Go to turn 1" }).click();
  await expect(card).toHaveCount(0);
  await expect(page.locator(".turn").last()).toBeInViewport();
});

test("the memory shows everything recorded, and undo takes it back", async ({ page }) => {
  await learned(page);
  await button(page, "What the story remembers").click();
  const memory = page.getByRole("dialog", { name: "What the story remembers" });
  await memory.getByRole("button", { name: "Brisa Fenn" }).click();
  await expect(page.getByRole("dialog")).toContainText(KEY);
  await button(page, "Show everything").click();
  await expect(memory).toContainText("People");
  await expect(memory).not.toContainText("doesn’t know"); // spoilers are off
  await button(page, "Back to the story").click();
  await button(page, "Undo the last turn").click();
  await expect(page.locator(".move")).toHaveCount(0);
  await button(page, "What the story remembers").click();
  await expect(memory).toBeVisible();
  await expect(page.getByText(KEY)).toHaveCount(0);
});

test("a move that clashes waits for the player, who has the last word", async ({ page }) => {
  await learned(page);
  await send(page, "I take the key. [clash]");
  await expect(page.getByText("This goes against something you know")).toBeVisible();
  await expect(page.locator(".clashes")).toContainText("You wrote: I take the key.");
  await button(page, "Change my move").click();
  await expect(page.getByLabel("Your move")).toHaveValue("I take the key. [clash]");
  await page.getByLabel("Your move").press("Enter");
  await button(page, "Send it anyway").click();
  await expect(button(page, "Continue")).toBeEnabled();
  await expect(page.locator(".move")).toHaveCount(2);
  await expect(page.locator(".clashes")).toHaveCount(0);
});

test("a move sent during the checks waits, and can be taken back", async ({ page }) => {
  await start(page);
  await send(page, "I wait. [think]");
  await expect(page.getByText("Checking…")).toBeVisible();
  await send(page, "I knock.");
  await expect(page.getByText("Sent as soon as this reply is finished: I knock.")).toBeVisible();
  await expect(page.getByLabel("Your move")).toHaveValue("");
  await button(page, "Take it back").click();
  await expect(page.getByLabel("Your move")).toHaveValue("I knock.");
  await page.getByLabel("Your move").press("Enter");
  await expect(page.locator(".move")).toHaveCount(2);
  await expect(page.locator(".move").last()).toContainText("I knock.");
  await expect(button(page, "Continue")).toBeEnabled();
});

test("the record can be put right outside the story", async ({ page }) => {
  await start(page);
  await button(page, "Ask outside the story").click();
  await page.getByLabel("Your question").fill("Please remember that the bridge is down.");
  await page.keyboard.press("Enter");
  const log = page.getByRole("log");
  await log.getByRole("button", { name: "Change it" }).click();
  await expect(log).toContainText("Changed");
  await button(page, "Back to the story").click();
  await button(page, "What the story remembers").click();
  await expect(page.getByRole("dialog")).toContainText("the bridge is down.");
});
