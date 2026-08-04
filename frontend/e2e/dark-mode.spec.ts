import { expect, test } from "@playwright/test";

import { loginAsAdmin } from "./utils";

test.describe("dark mode", () => {
  test("toggling theme flips the html class and survives a reload", async ({ page }) => {
    await loginAsAdmin(page);

    const html = page.locator("html");
    const initiallyDark = ((await html.getAttribute("class")) ?? "").includes("dark");

    await page.getByRole("button", { name: "Toggle theme" }).click();
    await expect(html).toHaveClass(initiallyDark ? /^((?!dark).)*$/ : /dark/);

    const nowDark = ((await html.getAttribute("class")) ?? "").includes("dark");
    expect(nowDark).toBe(!initiallyDark);

    await page.reload({ waitUntil: "networkidle" });
    const afterReload = ((await html.getAttribute("class")) ?? "").includes("dark");
    expect(afterReload).toBe(nowDark);
  });
});
