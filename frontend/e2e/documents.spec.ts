import { expect, test } from "@playwright/test";

import { loginAsAdmin, SAMPLE_PDF_PATH } from "./utils";

test.describe("documents", () => {
  test("uploads a document and shows it in the table, then deletes it", async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto("/documents");

    await page.getByRole("button", { name: "Upload", exact: true }).click();
    await page.setInputFiles("#upload-file-input", SAMPLE_PDF_PATH);
    await page.getByRole("button", { name: "Admin" }).click();
    await page.getByRole("button", { name: "Upload", exact: true }).last().click();

    // Upload dialog closes on success (toast + row appears).
    await expect(page.getByText("Document uploaded")).toBeVisible({ timeout: 30_000 });
    const row = page.getByRole("row", { name: /it_security_policy\.pdf/ });
    await expect(row).toBeVisible();

    // Delete it back out via the confirm dialog so the test doesn't leave
    // artifacts behind in the shared demo dataset.
    await row.getByRole("button", { name: "Document actions" }).click();
    await page.getByRole("menuitem", { name: "Delete" }).click();
    await expect(page.getByText("Delete document?")).toBeVisible();
    await page.getByRole("button", { name: "Delete", exact: true }).click();

    await expect(page.getByText("Document deleted")).toBeVisible({ timeout: 10_000 });
    await expect(page.getByRole("row", { name: /it_security_policy\.pdf/ })).toHaveCount(0);
  });

  test("client-side validates unsupported file types before upload", async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto("/documents");

    await page.getByRole("button", { name: "Upload", exact: true }).click();
    await page.setInputFiles("#upload-file-input", {
      name: "malware.exe",
      mimeType: "application/octet-stream",
      buffer: Buffer.from("not a real document"),
    });
    await page.getByRole("button", { name: "Admin" }).click();
    await page.getByRole("button", { name: "Upload", exact: true }).last().click();

    await expect(page.getByText("Unsupported file type")).toBeVisible();
  });
});
