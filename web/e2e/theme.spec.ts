import { expect, test, type Page } from "@playwright/test";

import { start } from "./helpers";

/** What is really painted, not which setting was stored. The build once ignored the setting. */
async function painted(page: Page) {
  return page.evaluate(() => {
    const canvas = document.createElement("canvas").getContext("2d", { willReadFrequently: true })!;
    const brightness = (color: string) => {
      canvas.clearRect(0, 0, 1, 1);
      canvas.fillStyle = color;
      canvas.fillRect(0, 0, 1, 1);
      const [r, g, b] = canvas.getImageData(0, 0, 1, 1).data;
      return (r! + g! + b!) / 3;
    };
    const of = (selector: string, property: "color" | "backgroundColor") =>
      brightness(getComputedStyle(document.querySelector(selector)!)[property]);
    return {
      page: of("html", "backgroundColor"),
      ink: of("html", "color"),
      sidebar: of(".sidebar", "backgroundColor"),
      scheme: getComputedStyle(document.documentElement).colorScheme,
    };
  });
}

for (const computer of ["dark", "light"] as const) {
  test.describe(`on a computer set to ${computer}`, () => {
    test.use({ colorScheme: computer });

    test("the color setting decides what is painted, everywhere", async ({ page }) => {
      await start(page);
      const chat = page.url();
      const expectColors = async (theme: "light" | "dark") => {
        const seen = await painted(page);
        const [bright, dim] = theme === "light" ? ["page", "ink"] : (["ink", "page"] as const);
        expect(seen[bright as "page"], `${theme} on a ${computer} computer`).toBeGreaterThan(200);
        expect(seen[dim as "ink"], `${theme} on a ${computer} computer`).toBeLessThan(60);
        expect(seen.sidebar > 200).toBe(theme === "light");
      };
      await expectColors(computer); // nothing chosen, so it follows the computer
      for (const [label, theme] of [
        ["Light", "light"],
        ["Dark", "dark"],
        ["Same as system", computer],
      ] as const) {
        await page.goto("/#/settings");
        await page.getByText(label, { exact: true }).click();
        await expectColors(theme);
        await page.goto(chat);
        await page.reload();
        await expect(page.locator(".reply").first()).toBeVisible();
        await expectColors(theme);
      }
    });
  });
}
