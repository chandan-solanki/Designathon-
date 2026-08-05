import { expect, test } from "@playwright/test";

import { loginAsAdmin } from "./utils";

// Real local LLM generation (Ollama) can take well over a minute on CPU.
test.describe.configure({ timeout: 150_000 });

test.describe("chat", () => {
  test("streams a response with a typing indicator, markdown, and citations", async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto("/chat");

    // Longer than the 60 chars the chat header truncates a title to, and
    // unique per run — both avoid ambiguous matches against the header
    // title / sidebar history, which mirror the same question text.
    const question = `What is the password policy? Playwright chat streaming test marker ${Date.now()}`;
    await page.locator("textarea").fill(question);
    await page.keyboard.press("Enter");

    // Waiting phase: the user's message is echoed immediately. Match the
    // trailing ellipsis to land on the visible status line, not the
    // identically-worded (ellipsis-free) sr-only aria-live announcement.
    await expect(page.getByText(question, { exact: true })).toBeVisible();
    await expect(page.getByText("Searching knowledge base…")).toBeVisible();

    // Wait for the stream to resolve.
    await page.waitForSelector("text=Searching knowledge base…", { state: "hidden", timeout: 120_000 });
    await page.waitForFunction(
      () => !document.querySelector('.markdown-body[data-streaming="true"]'),
      { timeout: 60_000 }
    );

    // The assistant bubble rendered actual markdown (a <p> from the renderer),
    // not raw text.
    await expect(page.locator(".markdown-body")).toBeVisible();

    // A citations "Sources" footer is present (the seeded password policy doc
    // is retrievable and the model is instructed to always cite). Exact
    // match — "Generating from N sources" and the input-bar hint text both
    // contain the word "sources" too.
    await expect(page.getByText("Sources", { exact: true })).toBeVisible({ timeout: 30_000 });
  });

  test("shows copy and regenerate actions on the last assistant message", async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto("/chat");

    await page.locator("textarea").fill("What is the password policy?");
    await page.keyboard.press("Enter");
    await page.waitForSelector("text=Searching knowledge base", { state: "hidden", timeout: 120_000 });
    await page.waitForFunction(
      () => !document.querySelector('.markdown-body[data-streaming="true"]'),
      { timeout: 60_000 }
    );

    const lastBubble = page.locator('[class*="group/message"]').last();
    await lastBubble.hover();
    await expect(lastBubble.getByRole("button", { name: "Copy message" })).toBeVisible();
    await expect(lastBubble.getByRole("button", { name: "Regenerate response" })).toBeVisible();
  });
});
