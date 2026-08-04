import type { Page } from "@playwright/test";

export async function loginAsAdmin(page: Page) {
  await page.goto("/login");
  await page.getByText("Admin User").click();
  await page.waitForURL("**/dashboard", { timeout: 15_000 });
}

export const SAMPLE_PDF_PATH = "../sample_docs/it_security_policy.pdf";
