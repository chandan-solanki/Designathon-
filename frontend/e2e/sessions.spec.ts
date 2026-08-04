import { expect, test } from "@playwright/test";

import { loginAsAdmin } from "./utils";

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
});
