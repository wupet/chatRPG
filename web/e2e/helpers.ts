import { expect, type Page } from "@playwright/test";

export const FIRST_REPLY_END = "stops, and does not cross back.";

export async function start(page: Page, world = "isekai") {
  await page.goto(`/#/world/${world}`);
  await page.getByRole("button", { name: "Start a chat" }).click();
  await expect(page.getByLabel("Your move")).toBeVisible();
}

export async function send(page: Page, text: string) {
  await page.getByLabel("Your move").fill(text);
  await expect(page.getByRole("button", { name: "Send", exact: true })).toBeEnabled();
  await page.getByLabel("Your move").press("Enter");
}

export const scrollTop = (page: Page) => page.locator("main").evaluate((main) => main.scrollTop);

/** Starts a chat and gives it a name no other test uses. */
export async function startNamed(page: Page, name: string, world?: string) {
  await start(page, world);
  const id = page.url().split("/").at(-1)!;
  await page.request.patch(`/api/stories/${id}`, { data: { title: name } });
  return id;
}
