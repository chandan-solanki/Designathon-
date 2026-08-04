import { expect, test } from "@playwright/test";

import { loginAsAdmin } from "./utils";

test.describe("responsive layout", () => {
  test("desktop viewport shows the fixed sidebar, no hamburger", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await loginAsAdmin(page);

    await expect(page.locator("aside").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Open navigation" })).toBeHidden();
  });

  test("mobile viewport hides the fixed sidebar behind a drawer", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await loginAsAdmin(page);

    await expect(page.locator("aside").first()).toBeHidden();
    const hamburger = page.getByRole("button", { name: "Open navigation" });
    await expect(hamburger).toBeVisible();

    await hamburger.click();
    // Two <aside> nodes now exist (the always-mounted, hidden desktop one and
    // the drawer's) — target the one actually on screen.
    const drawer = page.locator("aside:visible");
    await expect(drawer).toBeVisible();
    await expect(drawer.getByText("Knowledge Assistant")).toBeVisible();

    await drawer.getByRole("link", { name: "Documents" }).click();
    await page.waitForURL("**/documents", { timeout: 10_000 });
    await expect(page.locator("aside:visible")).toHaveCount(0);
  });
});
