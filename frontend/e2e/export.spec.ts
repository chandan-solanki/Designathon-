import { expect, test } from "@playwright/test";

import { loginAsAdmin } from "./utils";

test.describe.configure({ timeout: 150_000 });

test.describe("conversation export", () => {
  test("exports the open conversation as Markdown and JSON downloads", async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto("/chat");

    const uniqueQuestion = `Playwright export test ${Date.now()}`;
    await page.locator("textarea").fill(uniqueQuestion);
    await page.keyboard.press("Enter");
    await page.waitForFunction(() => /\/chat\/[0-9a-f-]+$/.test(location.pathname), { timeout: 60_000 });

    // Scoped to the chat header, not the sidebar — every conversation row
    // also exposes a same-named "Conversation actions" button (see
    // conversation-row.tsx), and the shared demo backend accumulates
    // conversations across test runs.
    const header = page.getByTestId("chat-header");
    await header.getByRole("button", { name: "Conversation actions" }).click();
    await page.getByRole("menuitem", { name: "Export" }).click();

    const [mdDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("menuitem", { name: "Markdown" }).click(),
    ]);
    expect(mdDownload.suggestedFilename()).toMatch(/\.md$/);
    await expect(page.getByText("Conversation exported")).toBeVisible();

    await header.getByRole("button", { name: "Conversation actions" }).click();
    await page.getByRole("menuitem", { name: "Export" }).click();
    const [jsonDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("menuitem", { name: "JSON" }).click(),
    ]);
    expect(jsonDownload.suggestedFilename()).toMatch(/\.json$/);
  });
});
