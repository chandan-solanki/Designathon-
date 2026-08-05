import { expect, test } from "@playwright/test";

import { loginAsAdmin } from "./utils";

test.describe("keyboard shortcuts", () => {
  test("Ctrl+K opens the command palette, filters, and closes on Escape", async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto("/dashboard");

    await page.keyboard.press("Control+k");
    const palette = page.getByPlaceholder("Jump to a page or conversation…");
    await expect(palette).toBeVisible();

    await palette.fill("Search");
    await expect(page.getByRole("button", { name: "Search", exact: true })).toBeVisible();

    await page.keyboard.press("Escape");
    await expect(palette).not.toBeVisible();
  });

  test("Ctrl+/ navigates to chat and focuses the message input", async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto("/dashboard");

    await page.keyboard.press("Control+/");
    await page.waitForURL("**/chat");
    await expect(page.locator("#chat-message-input")).toBeFocused();
  });
});
