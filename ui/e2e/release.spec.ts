import { expect, type Page, test } from "@playwright/test";

const CHANGELOG = "https://example.com/CHANGELOG.md";

async function answerCheck(page: Page, answer: object): Promise<string[]> {
  const asked: string[] = [];
  await page.route("**/api/v1/health/release", (route) => {
    asked.push(route.request().method());
    return route.fulfill({ json: { changelog: CHANGELOG, ...answer } });
  });
  return asked;
}

test("the update check asks only when pressed and links a newer release's changelog", async ({ page }) => {
  const asked = await answerCheck(page, { latest: "99.0.0", newer: true });
  await page.goto("/");
  const bar = page.getByRole("contentinfo");
  await expect(bar.getByRole("button", { name: "check for updates" })).toBeVisible();
  expect(asked).toEqual([]);

  await bar.getByRole("button", { name: "check for updates" }).click();

  const notice = bar.getByRole("link", { name: "v99.0.0 available" });
  await expect(notice).toHaveAttribute("href", CHANGELOG);
  expect(asked).toEqual(["POST"]);
  await page.screenshot({ path: "test-results/release-notice.png" });
});

test("the update check says when the release is current or PyPI did not answer", async ({ page }) => {
  await answerCheck(page, { latest: "0.0.1", newer: false });
  await page.goto("/");
  const bar = page.getByRole("contentinfo");
  await bar.getByRole("button", { name: "check for updates" }).click();
  await expect(bar.getByRole("button", { name: "up to date" })).toBeVisible();

  await page.unroute("**/api/v1/health/release");
  await answerCheck(page, { latest: null, newer: false });
  await bar.getByRole("button", { name: "up to date" }).click();
  await expect(bar.getByRole("button", { name: "no answer from PyPI" })).toBeVisible();

  await page.unroute("**/api/v1/health/release");
  await page.route("**/api/v1/health/release", (route) =>
    route.fulfill({ status: 403, json: { detail: "admin only" } }),
  );
  await bar.getByRole("button", { name: "no answer from PyPI" }).click();
  await expect(bar.getByRole("button", { name: "check failed" })).toBeVisible();
});
