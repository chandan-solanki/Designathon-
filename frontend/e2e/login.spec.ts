import { expect, test } from "@playwright/test";

import { loginAsAdmin } from "./utils";

test.describe("login", () => {
  test("unauthenticated visitors are redirected to /login", async ({ page }) => {
    await page.goto("/dashboard");
    await page.waitForURL("**/login", { timeout: 10_000 });
    await expect(page.getByText("Choose a demo account")).toBeVisible();
  });

  test("shows all demo personas with their access groups", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByText("Admin User")).toBeVisible();
    await expect(page.getByText("HR User")).toBeVisible();
    await expect(page.getByText("Finance User")).toBeVisible();
    await expect(page.getByText("Employee User")).toBeVisible();
  });

  test("logs in and lands on the dashboard", async ({ page }) => {
    await loginAsAdmin(page);
    await expect(page.getByText("Welcome, admin")).toBeVisible();
  });

  test("sign out returns to the login screen", async ({ page }) => {
    await loginAsAdmin(page);
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.waitForURL("**/login", { timeout: 10_000 });
  });
});
