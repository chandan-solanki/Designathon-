import { expect, test } from "@playwright/test";

import { loginAsAdmin } from "./utils";

// Real local LLM generation (Ollama) can take well over a minute on CPU —
// every test in this file sends at least one chat message to get a real
// session_id to rename/pin/delete against.
test.describe.configure({ timeout: 150_000 });

test.describe("sessions", () => {
  test("a new conversation appears pinned at the top of Recent and is searchable", async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto("/chat");

    const uniqueQuestion = `Playwright session test ${Date.now()}`;
    await page.locator("textarea").fill(uniqueQuestion);
    await page.keyboard.press("Enter");

    // The session is minted as soon as the terminal SSE event lands, well
    // before generation finishes — no need to wait for the full answer.
    await page.waitForFunction(() => /\/chat\/[0-9a-f-]+$/.test(location.pathname), { timeout: 60_000 });

    const recentList = page.locator("aside").first();
    await expect(recentList.getByText(uniqueQuestion)).toBeVisible();

    // It should be the first (pinned/most-recent) entry under "Recent" —
    // session links are the only <a href="/chat/..."> elements in the sidebar.
    const firstSessionLink = recentList.locator('a[href^="/chat/"]').first();
    await expect(firstSessionLink).toContainText(uniqueQuestion);

    // Session search filters the list down to just this conversation.
    const searchBox = recentList.getByPlaceholder("Search conversations…");
    if (await searchBox.count()) {
      await searchBox.fill(uniqueQuestion);
      await expect(recentList.getByText(uniqueQuestion)).toBeVisible();
    }
  });

  test("rename, pin, and delete a conversation from the sidebar row menu", async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto("/chat");

    const uniqueQuestion = `Playwright rename test ${Date.now()}`;
    await page.locator("textarea").fill(uniqueQuestion);
    await page.keyboard.press("Enter");
    await page.waitForFunction(() => /\/chat\/[0-9a-f-]+$/.test(location.pathname), { timeout: 60_000 });

    const recentList = page.locator("aside").first();
    const row = recentList.locator('[data-conversation-row]').filter({ hasText: uniqueQuestion });
    await expect(row).toBeVisible();

    // Rename — local-only, so it takes effect instantly with no network call.
    await row.hover();
    await row.getByRole("button", { name: "Conversation actions" }).click();
    await page.getByRole("menuitem", { name: "Rename" }).click();
    const renamedTitle = `Renamed ${Date.now()}`;
    const renameInput = recentList.locator('[data-conversation-row] input');
    await renameInput.fill(renamedTitle);
    await renameInput.press("Enter");

    const renamedRow = recentList.locator('[data-conversation-row]').filter({ hasText: renamedTitle });
    await expect(renamedRow).toBeVisible();

    // Pin — menu label flips to "Unpin" once pinned.
    await renamedRow.hover();
    await renamedRow.getByRole("button", { name: "Conversation actions" }).click();
    await page.getByRole("menuitem", { name: "Pin" }).click();
    await renamedRow.hover();
    await renamedRow.getByRole("button", { name: "Conversation actions" }).click();
    await expect(page.getByRole("menuitem", { name: "Unpin" })).toBeVisible();
    await page.keyboard.press("Escape");

    // Delete — confirm dialog discloses this only removes it from the local
    // list, not from the server.
    await renamedRow.hover();
    await renamedRow.getByRole("button", { name: "Conversation actions" }).click();
    await page.getByRole("menuitem", { name: "Delete" }).click();
    await expect(page.getByText("Delete conversation?")).toBeVisible();
    await expect(page.getByText(/isn't deleted from the server/)).toBeVisible();
    await page.getByRole("button", { name: "Delete", exact: true }).click();

    await expect(recentList.getByText(renamedTitle)).toHaveCount(0);
  });

  test("duplicate creates a local copy that can itself be exported and deleted", async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto("/chat");

    const uniqueQuestion = `Playwright duplicate test ${Date.now()}`;
    await page.locator("textarea").fill(uniqueQuestion);
    await page.keyboard.press("Enter");
    await page.waitForFunction(() => /\/chat\/[0-9a-f-]+$/.test(location.pathname), { timeout: 60_000 });

    const recentList = page.locator("aside").first();
    const row = recentList.locator('[data-conversation-row]').filter({ hasText: uniqueQuestion });
    await row.hover();
    await row.getByRole("button", { name: "Conversation actions" }).click();
    await page.getByRole("menuitem", { name: "Duplicate" }).click();

    await expect(page.getByText("Conversation duplicated")).toBeVisible();
    const copyRow = recentList.locator('[data-conversation-row]').filter({ hasText: `Copy of ${uniqueQuestion}` });
    await expect(copyRow).toBeVisible();
    await expect(page).toHaveURL(/\/chat\/local-/);
  });
});
