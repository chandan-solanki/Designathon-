import { expect, test } from "@playwright/test";

import { loginAsAdmin } from "./utils";

test.describe("settings", () => {
  test("theme and font size choices persist across reload", async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto("/settings");

    await page.getByRole("button", { name: "Dark" }).click();
    await expect(page.locator("html")).toHaveClass(/dark/);

    // Scoped to <main> — the sidebar renders its own "Recent" sort combobox
    // once enough conversations have accumulated (shared demo backend
    // across test runs), which would otherwise collide with `.first()`.
    const main = page.getByRole("main");
    await main.getByRole("combobox").first().click();
    await page.getByRole("option", { name: "Large" }).click();
    await expect(page.locator("html")).toHaveAttribute("data-font-size", "lg");

    await page.reload();

    await expect(page.locator("html")).toHaveClass(/dark/);
    await expect(page.locator("html")).toHaveAttribute("data-font-size", "lg");
  });

  test("compact mode toggles a data attribute on <html>", async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto("/settings");

    await page.getByRole("checkbox", { name: /compact mode/i }).click();
    await expect(page.locator("html")).toHaveAttribute("data-compact", "true");
  });
});
