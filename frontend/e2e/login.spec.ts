import { expect, test } from "@playwright/test";

import { loginAsAdmin } from "./utils";

test.describe("login", () => {
  test("unauthenticated visitors are redirected to /login", async ({ page }) => {
    await page.goto("/dashboard");
    await page.waitForURL("**/login", { timeout: 10_000 });
    await expect(page.getByRole("heading", { name: "Developer Login" })).toBeVisible();
  });

  test("shows the Microsoft button and, unconfigured, disables it with an explanation", async ({ page }) => {
    await page.goto("/login");
    const microsoftButton = page.getByRole("button", { name: "Sign in with Microsoft" });
    await expect(microsoftButton).toBeVisible();
    await expect(microsoftButton).toBeDisabled();
    await expect(page.getByText(/Microsoft sign-in isn.t configured yet/)).toBeVisible();
  });

  test("shows all demo personas with their access groups", async ({ page }) => {
    await page.goto("/login");
    await page.getByRole("combobox", { name: "Select a user" }).click();
    for (const name of ["Admin User", "HR User", "Finance User", "Employee User"]) {
      await expect(page.getByRole("option", { name })).toBeVisible();
    }
    await page.getByRole("option", { name: "HR User" }).click();
    // "HR" alone would also match the avatar-initials span, so scope to the
    // actual group badges next to it.
    await expect(page.getByText("AllEmployees")).toBeVisible();
    await expect(page.locator('[data-slot="badge"]', { hasText: "HR" })).toBeVisible();
  });

  test("logs in and lands on the dashboard", async ({ page }) => {
    await loginAsAdmin(page);
    // The dashboard header is titled "Dashboard" with a product subtitle; it
    // previously greeted the user by name ("Welcome, admin").
    await expect(page.getByRole("heading", { level: 1, name: "Dashboard" })).toBeVisible();
    await expect(page.getByText("Enterprise Retrieval-Augmented Generation Platform")).toBeVisible();
  });

  test("sign out returns to the login screen", async ({ page }) => {
    await loginAsAdmin(page);
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.waitForURL("**/login", { timeout: 10_000 });
  });

  test("respects the dark mode toggle before signing in", async ({ page }) => {
    await page.goto("/login");
    await page.emulateMedia({ colorScheme: "dark" });
    await page.reload();
    await expect(page.locator("html")).toHaveClass(/dark/);
    await expect(page.getByRole("heading", { name: "Developer Login" })).toBeVisible();
  });

  test("mobile viewport stacks both sections without horizontal overflow", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "Enterprise Login" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Developer Login" })).toBeVisible();
    const bodyWidth = await page.evaluate(() => document.body.scrollWidth);
    expect(bodyWidth).toBeLessThanOrEqual(390);
  });
});
