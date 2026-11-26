import { expect, test } from "@playwright/test";

test("investigate, reject, approve, apply, verify, and export", async ({
  page,
}) => {
  await page.goto("/");
  await page
    .getByLabel("Scenario", { exact: true })
    .selectOption("payment_timeout");
  await page.getByRole("button", { name: "Launch scenario" }).click();
  await page.getByRole("button", { name: "Start investigation" }).click();
  await expect(
    page.getByText("payments emitted an abnormal response:", { exact: false }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Inspect evidence" }).click();
  await expect(
    page.getByText("payment request reached deadline"),
  ).toBeVisible();
  await page.getByRole("button", { name: "Overview", exact: true }).click();
  await page.getByRole("button", { name: "Create proposal" }).click();
  await expect(
    page.getByRole("button", { name: "Approve", exact: true }),
  ).toBeDisabled();
  await page.getByLabel("Demo role").selectOption("approver");
  await page.getByLabel("Review reason").fill("Request a new review");
  await page.getByRole("button", { name: "Reject", exact: true }).click();
  await expect(
    page.getByText("Proposal rejected", { exact: true }),
  ).toBeVisible();
  await page.getByLabel("Demo role").selectOption("investigator");
  await page.getByRole("button", { name: "Create proposal" }).click();
  await page.getByLabel("Demo role").selectOption("approver");
  await page.getByLabel("Review reason").fill("Evidence and target confirmed");
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Execute approved change" }).click();
  await expect(
    page.getByText("verified", { exact: true }).first(),
  ).toBeVisible();
  if (process.env.SENTINEL_SCREENSHOT) {
    await page.screenshot({
      path: process.env.SENTINEL_SCREENSHOT,
      fullPage: true,
    });
  }
  await page.reload();
  await expect(
    page.getByText("verified", { exact: true }).first(),
  ).toBeVisible();
  const downloadEvent = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download postmortem" }).click();
  expect((await downloadEvent).suggestedFilename()).toMatch(
    /^incident-.*\.md$/,
  );
});

test("benchmark and mobile role restrictions", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Incident command" }),
  ).toBeVisible();
  await page.getByLabel("Demo role").selectOption("viewer");
  await expect(
    page.getByRole("button", { name: "Launch scenario" }),
  ).toBeDisabled();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(360);
  await page.getByLabel("Demo role").selectOption("investigator");
  await page.getByRole("button", { name: "Evaluation", exact: true }).click();
  await page.getByRole("button", { name: "Run simulator benchmark" }).click();
  await expect(page.getByText("30/30", { exact: true })).toBeVisible();
  await expect(page.getByText("28/30", { exact: true })).toBeVisible();
});
