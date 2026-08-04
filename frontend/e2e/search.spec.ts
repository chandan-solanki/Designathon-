import { expect, test } from "@playwright/test";

import { loginAsAdmin } from "./utils";

test.describe("search", () => {
  test("returns scored, highlighted results and supports the document filter", async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto("/search");

    await page.getByPlaceholder("Search the knowledge base…").fill("password requirements");
    await page.getByRole("button", { name: "Search", exact: true }).click();

    await page.waitForFunction(() => !document.querySelector(".animate-pulse"), { timeout: 30_000 });

    // At least one result, with a numeric score badge and highlighted terms.
    await expect(page.locator("mark").first()).toBeVisible();
    await expect(page.getByText(/^\d\.\d{3}$/).first()).toBeVisible();

    const resultsLabel = page.getByText(/of \d+ results/);
    await expect(resultsLabel).toBeVisible();
    const beforeText = await resultsLabel.textContent();

    // Narrowing to a single document should never increase the visible count.
    await page.getByText("All documents", { exact: true }).click();
    await page.getByRole("option").nth(1).click();
    const afterText = await resultsLabel.textContent();
    const beforeCount = Number(beforeText?.match(/(\d+) of/)?.[1] ?? 0);
    const afterCount = Number(afterText?.match(/(\d+) of/)?.[1] ?? 0);
    expect(afterCount).toBeLessThanOrEqual(beforeCount);
  });

  test("expands and collapses a long chunk", async ({ page }) => {
    // Nearest-neighbor retrieval always returns its top-K results for any
    // query (there's no relevance floor in the backend), so a literal
    // "no matches" empty state isn't reachable for a full-access user —
    // this instead exercises the other search-result affordance: the
    // show more/less toggle on long chunks.
    await loginAsAdmin(page);
    await page.goto("/search");

    await page.getByPlaceholder("Search the knowledge base…").fill("password construction requirements");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.waitForFunction(() => !document.querySelector(".animate-pulse"), { timeout: 30_000 });

    const showMore = page.getByRole("button", { name: "Show more" }).first();
    await expect(showMore).toBeVisible();
    await showMore.click();
    await expect(page.getByRole("button", { name: "Show less" }).first()).toBeVisible();
  });
});
