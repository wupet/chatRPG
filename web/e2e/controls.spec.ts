import { expect, test, type Page } from "@playwright/test";

import { FIRST_REPLY_END, send, start } from "./helpers";

const SECOND_REPLY_END = "when you take the other end.";
const moves = (page: Page) => page.locator(".move p");
const button = (page: Page, name: string | RegExp) => page.getByRole("button", { name });

async function twoTurns(page: Page) {
  await start(page);
  await send(page, "I wait.");
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  await send(page, "I knock.");
  await expect(page.getByText(SECOND_REPLY_END)).toBeVisible();
  await expect(button(page, "Continue")).toBeEnabled();
}

test("undo and redo, also after a reload", async ({ page }) => {
  await twoTurns(page);
  await button(page, "Undo the last turn").click();
  await expect(moves(page)).toHaveText([/I wait\./]);
  await page.reload();
  await expect(moves(page)).toHaveText([/I wait\./]);
  await button(page, "Undo the last turn").click();
  await expect(moves(page)).toHaveCount(0);
  await expect(button(page, "Undo the last turn")).toBeDisabled();
  await button(page, "Redo the next turn").click();
  await button(page, "Redo the next turn").click();
  await expect(moves(page)).toHaveCount(2);
  await expect(button(page, "Redo the next turn")).toBeDisabled();
});

test("new replies are versions, with a note if wanted", async ({ page }) => {
  await start(page);
  await send(page, "I wait.");
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  await button(page, "New reply").click();
  await expect(page.getByText("2 of 2")).toBeVisible();
  await expect(page.getByText(FIRST_REPLY_END)).toHaveCount(0);
  await button(page, "With a note").click();
  await page.getByLabel("What should be different?").fill("Quieter, please");
  await page.keyboard.press("Enter");
  await expect(page.getByText("3 of 3")).toBeVisible();
  await expect(page.getByText("Your note: Quieter, please")).toBeVisible();
  await button(page, "Earlier version").click();
  await expect(page.getByText("2 of 3")).toBeVisible();
  await button(page, "Earlier version").click();
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  await expect(button(page, "Earlier version")).toBeDisabled();
  await expect(moves(page)).toHaveCount(1);
});

test("a new branch is announced even when the story loads after the words", async ({ page }) => {
  await twoTurns(page);
  await page.route(/\/api\/stories\/[^/]+$/, async (route) => {
    await new Promise((done) => setTimeout(done, 4000));
    await route.continue();
  });
  const first = page.locator(".turn", { hasText: "I wait." });
  await first.hover();
  await first.getByRole("button", { name: "Edit this move" }).click();
  await page.getByLabel("Your move, edited").fill("I run.");
  await button(page, "Write from here").click();
  await expect(button(page, "Continue")).toBeEnabled();
  await expect(page.getByText("The original is kept as “Main”")).toHaveCount(0);
  await expect(page.getByText("The original is kept as “Main”")).toBeVisible();
});

test("editing an earlier move keeps the original in its own branch", async ({ page }) => {
  await twoTurns(page);
  const first = page.locator(".turn", { hasText: "I wait." });
  await first.hover();
  await first.getByRole("button", { name: "Edit this move" }).click();
  await expect(page.getByText("The original stays as it is")).toBeVisible();
  await page.getByLabel("Your move, edited").fill("I run.");
  await button(page, "Write from here").click();
  await expect(moves(page)).toHaveText([/I run\./]);
  await expect(page.getByText("The original is kept as “Main”")).toBeVisible();
  await button(page, "Go back to it").click();
  await expect(moves(page)).toHaveText([/I wait\./, /I knock\./]);

  await button(page, "Branch: Main").click();
  const list = page.getByRole("dialog");
  await expect(list).toContainText("splits off at the opening");
  await list.getByRole("button", { name: "Rename I run." }).click();
  await list.getByLabel("Branch name").fill("The fast way");
  await page.keyboard.press("Enter");
  await list.getByRole("button", { name: /^The fast way/ }).click();
  await expect(moves(page)).toHaveText([/I run\./]);
  await expect(button(page, "Branch: The fast way")).toBeVisible();
});

test("going another way after undo says where the rest went", async ({ page }) => {
  await twoTurns(page);
  await button(page, "Undo the last turn").click();
  await send(page, "I leave.");
  await expect(page.getByText("What you undid is kept as a branch, “I knock.”")).toBeVisible();
});

test("a failed rewrite can be dropped for the original", async ({ page }) => {
  await twoTurns(page);
  const second = page.locator(".turn", { hasText: "I knock." });
  await second.getByRole("button", { name: "Edit this move" }).click();
  await page.getByLabel("Your move, edited").fill("I kick it. [fail]");
  await button(page, "Write from here").click();
  await expect(page.getByRole("alert")).toBeVisible();
  await button(page, "Keep the original").click();
  await expect(moves(page)).toHaveText([/I wait\./, /I knock\./]);
  await expect(page.getByText(SECOND_REPLY_END)).toBeVisible();
});

test("continue goes on without a move", async ({ page }) => {
  await start(page);
  await button(page, "Continue").click();
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  await expect(moves(page)).toHaveCount(0);
  await expect(page.locator(".turn")).toHaveCount(2);
});

test("a move shows its actions, speech and reasons apart", async ({ page }) => {
  await start(page);
  await send(page, '*nods* "Fine." (I am lying.)');
  await expect(page.locator(".part-action")).toHaveText("nods");
  await expect(page.locator(".part-speech")).toHaveText('"Fine."');
  await expect(page.locator(".part-context")).toHaveText("(I am lying.)");
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  await expect(page.getByText("opened and never closed")).toHaveCount(0);
  await send(page, "*waves at them");
  await expect(page.getByText("opened and never closed")).toBeVisible();
});

test("ideas go into an empty box and are never sent by themselves", async ({ page }) => {
  await start(page);
  await button(page, "Help me write").click();
  const ideas = page.locator(".drafts button");
  await expect(ideas).toHaveCount(3);
  await button(page, "Other ideas").click();
  await expect(ideas).toHaveCount(3);
  const words = await ideas.nth(1).innerText();
  await ideas.nth(1).click();
  await expect(page.getByLabel("Your move")).toHaveValue(words);
  await expect(moves(page)).toHaveCount(0);
});

test("typed text is written out more fully, and comes back in one click", async ({ page }) => {
  await start(page);
  const box = page.getByLabel("Your move");
  await box.fill('I nod. "Fine."');
  await button(page, "Help me write").click();
  await expect(box).toHaveValue(/looks around once more.*I nod\. "Fine\."$/);
  await expect(moves(page)).toHaveCount(0);
  await button(page, "Try again").click();
  await expect(button(page, "Try again")).toBeVisible();
  // Once it is edited, another try would throw the edits away, so there is none.
  await box.press("End");
  await box.pressSequentially(" Maybe.");
  await expect(button(page, "Try again")).toHaveCount(0);
  await button(page, "Put my own text back").click();
  await expect(box).toHaveValue('I nod. "Fine."');
  await expect(button(page, "Put my own text back")).toHaveCount(0);
});

test("a line that speaks for the player is taken out, and it says so", async ({ page }) => {
  await start(page);
  await send(page, "I wait. [speak]");
  await page.getByText("1 line put right").click();
  await expect(page.locator(".behind del")).toHaveText('"Fine, I agree," you say.');
  await expect(page.locator(".turn .reply").last()).not.toContainText("I agree");
});

test("the character can be described before the start and at any time", async ({ page }) => {
  await page.goto("/#/world/isekai");
  await page.locator("summary", { hasText: "Your character" }).click();
  await page.getByLabel("Personality").fill("Easily flustered.");
  await button(page, "Start a chat").click();
  await button(page, "Story settings").click();
  await expect(page.getByLabel("Personality")).toHaveValue("Easily flustered.");
  await page.getByLabel("Way of speaking").fill("Rambles.");
  await page.getByRole("radio", { name: /^Rich A/ }).check();
  await button(page, "Save changes").click();
  await expect(page.getByText("The story settings are changed")).toBeVisible();
  await page.reload();
  await button(page, "Story settings").click();
  await expect(page.getByLabel("Way of speaking")).toHaveValue("Rambles.");
  await expect(page.getByRole("radio", { name: /^Rich A/ })).toBeChecked();
});

test("talk outside the story stays outside, and can change settings", async ({ page }) => {
  await start(page);
  const reply = await page.locator(".reply").innerText();
  await button(page, "Ask outside the story").click();
  await page.getByLabel("Your question").fill("Please write shorter replies.");
  await page.keyboard.press("Enter");
  const log = page.getByRole("log");
  await expect(log).toContainText("Reply length");
  await log.getByRole("button", { name: "Change it" }).click();
  await expect(log).toContainText("Changed");
  await button(page, "Back to the story").click();
  await expect(page.locator(".reply")).toHaveText(reply, { useInnerText: true });
  await expect(moves(page)).toHaveCount(0);
  await button(page, "Story settings").click();
  await expect(page.getByRole("radio", { name: /^Shorter/ })).toBeChecked();
  await button(page, "Cancel").click();
  await button(page, "Undo the settings change").click();
  await expect(page.getByText("The change to the story settings is undone.")).toBeVisible();
  await button(page, "Story settings").click();
  await expect(page.getByRole("radio", { name: /^Shorter/ })).not.toBeChecked();
});

test("a world's choices, genres and tags can be changed before starting", async ({ page }) => {
  await page.goto("/#/world/isekai");
  await page.getByText("Genres, tags and writing").click();
  await button(page, "Remove Isekai").click();
  await page.getByLabel("Add a tag").fill("Talking cats");
  await page.keyboard.press("Enter");
  await page.getByLabel("What Talking cats means here").fill("They have opinions.");
  await page.getByLabel("What kind of tag Talking cats is").fill("trope");
  await page.getByLabel("Another main genre").fill("Horror");
  await button(page, "Change").click();
  const notes = page.getByLabel("Notes for the storyteller");
  await expect(notes).not.toHaveValue(""); // the author's
  await notes.fill("No rain, please.");
  await button(page, "Start a chat").click();
  await button(page, "Story settings").click();
  await expect(notes).toHaveValue("No rain, please.");
  await expect(page.getByLabel("What kind of tag Talking cats is")).toHaveValue("trope");
  await expect(page.getByLabel("What Talking cats means here")).toHaveValue("They have opinions.");
  await expect(page.getByLabel("What Horror means here")).toBeVisible();
  await expect(page.getByLabel("What Isekai means here")).toHaveCount(0);
  // They can still change once the story is going.
  await button(page, "Remove Talking cats").click();
  await button(page, "Save changes").click();
  await expect(page.getByText("The story settings are changed")).toBeVisible();
  await page.reload();
  await button(page, "Story settings").click();
  await expect(page.getByLabel("What Horror means here")).toBeVisible();
  await expect(page.getByLabel("What Talking cats means here")).toHaveCount(0);
});

test("selected words are explained only when asked", async ({ page }) => {
  await start(page);
  let asked = 0;
  page.on("request", (request) => void (asked += request.url().endsWith("/lookup") ? 1 : 0));
  await page.locator(".reply p").first().dblclick({ position: { x: 60, y: 12 } });
  const words = (await page.evaluate(() => getSelection()!.toString())).trim();
  expect(words).not.toBe("");
  await expect(button(page, "Explain")).toBeVisible();
  expect(asked).toBe(0);
  await button(page, "Explain").click();
  await expect(page.locator(".explanation")).toContainText(`“${words}” is explained here`);
  expect(asked).toBe(1);
  await page.keyboard.press("Escape");
  await expect(page.locator(".explanation")).toHaveCount(0);
  await expect(moves(page)).toHaveCount(0);
});

test("a refusal is named, and another model can be chosen", async ({ page }) => {
  await start(page);
  await send(page, "I wait. [refuse]");
  const alert = page.getByRole("alert");
  await expect(alert).toContainText("The model refused to write this");
  await expect(page.getByText("I can't continue with this scene")).toHaveCount(0);
  await button(page, "Choose another model").click();
  await expect(page.getByRole("dialog")).toContainText("Model for this chat");
  await button(page, "Done").click();
  await button(page, "Try again").click();
  await expect(alert).toContainText("The model refused to write this");
  await button(page, "Change my move").click();
  await expect(page.getByLabel("Your move")).toHaveValue("I wait. [refuse]");
});

test("the plan shows only with spoilers on", { tag: "@settings" }, async ({ page }) => {
  await start(page);
  await send(page, "I wait.");
  await expect(page.getByText(FIRST_REPLY_END)).toBeVisible();
  await expect(button(page, "Continue")).toBeEnabled();
  await expect(page.getByText("Plan behind this reply")).toHaveCount(0);
  const story = page.url();
  await page.goto("/#/settings");
  await page.getByLabel(/^Show what my character doesn’t know/).check();
  await page.getByText("Planning, checking and remembering").click();
  const planned = page.getByLabel(/^Plan replies by Practice/);
  await expect(planned).not.toBeChecked(); // off unless somebody wants it
  await planned.check();
  await page.goto(story);
  await send(page, "I knock.");
  await expect(page.getByText(SECOND_REPLY_END)).toBeVisible();
  await expect(button(page, "Continue")).toBeEnabled();
  await page.getByText("Plan behind this reply").last().click();
  await expect(page.getByText("Finding out who is behind the door")).toBeVisible();
  await page.goto("/#/settings");
  await page.getByLabel(/^Show what my character doesn’t know/).uncheck();
  await page.getByText("Planning, checking and remembering").click();
  await planned.uncheck();
});

test("my characters start stories, which keep a copy", { tag: "@settings" }, async ({ page }) => {
  await page.goto("/#/characters");
  await button(page, "New character").click();
  await expect(button(page, "Save character")).toBeDisabled();
  await page.getByLabel("Name").fill("Ada Quill");
  await page.getByLabel("Who they are").fill("A clockmaker.");
  await page.getByLabel(/^Start new stories with this character/).check();
  await button(page, "Save character").click();
  await expect(page.locator(".personas")).toContainText("Starts new stories");

  await page.goto("/#/world/mystery");
  const from = page.getByLabel("Start from");
  const chosen = from.locator("option:checked");
  await expect(chosen).toHaveText("Ada Quill");
  await from.selectOption({ label: "Winifred Okoro" });
  await expect(chosen).toHaveText("Winifred Okoro");
  await from.selectOption({ label: "Ada Quill" });
  await button(page, "Start a chat").click();
  await button(page, "Story settings").click();
  await expect(page.getByLabel("Name")).toHaveValue("Ada Quill");
  await page.getByLabel("Who they are").fill("A retired clockmaker.");
  await button(page, "Save changes").click();
  await expect(page.getByText("The story settings are changed")).toBeVisible();

  await page.goto("/#/characters");
  await expect(page.locator(".personas")).toContainText("A clockmaker.");
  await button(page, "Delete Ada Quill").click();
  await button(page, "Delete character").click();
  await expect(page.locator(".personas")).toHaveCount(0);
});

test("deleting a chat clears its unsent text in other tabs too", async ({ page, context }) => {
  await start(page);
  const address = page.url();
  await page.getByLabel("Your move").fill("Something private.");
  const other = await context.newPage();
  await other.goto(address);
  await expect(other.getByLabel("Your move")).toHaveValue("Something private.");
  await other.getByLabel("Your move").fill("Something else that is private.");

  await button(page, "Chat details").click();
  await button(page, "Delete chat").click();
  await page.getByRole("dialog", { name: /^Delete/ }).getByText("Delete chat").click();
  await expect(other.getByLabel("Your move")).toHaveValue("");
  await other.getByLabel("Your move").fill("Typed after that.");
  await expect(other.getByLabel("Your move")).toHaveValue("Typed after that.");
  for (const tab of [page, other]) {
    const kept = await tab.evaluate(() => JSON.stringify({ ...localStorage }));
    expect(kept).not.toContain("private");
    expect(kept).not.toContain("Typed after that");
  }
});

test("each job can have its own model", { tag: "@settings" }, async ({ page }) => {
  await page.goto("/#/settings");
  await page.getByText("Models for the other jobs").click();
  const job = page.getByLabel(/^Word lookup/);
  await expect(job).toHaveValue("");
  await job.selectOption({ label: "Practice model" });
  await page.reload();
  await page.getByText("Models for the other jobs").click();
  await expect(job).toHaveValue("practice");
  await job.selectOption({ label: "Chosen by the app" });
  await expect(job).toHaveValue("");
});

test("every control works on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await twoTurns(page);
  const fits = async () =>
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
    ).toBeLessThanOrEqual(0);
  await fits();
  await page.locator(".turn", { hasText: "I wait." }).getByLabel("Edit this move").click();
  await page.getByLabel("Your move, edited").fill("I run.");
  await fits();
  await button(page, "Write from here").click();
  await expect(button(page, "Branch: I run.")).toBeVisible();
  await fits();
  for (const [name, inside] of [
    ["Story settings", "Main genre"],
    ["Ask outside the story", "Nobody in the story hears this"],
    ["Help me write", "Other ideas"],
    ["Branch: I run.", "splits off"],
  ] as const) {
    await expect(button(page, name)).toBeInViewport();
    await button(page, name).click();
    await expect(page.getByRole("dialog").getByText(inside).first()).toBeVisible();
    await fits();
    await page.keyboard.press("Escape");
  }
});
