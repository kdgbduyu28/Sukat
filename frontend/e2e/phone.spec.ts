import type { Page } from "@playwright/test";
import { expect, expectAccessible, expectLoaded, open, signIn, test } from "./fixtures.ts";

test.beforeEach(({ page }) => signIn(page));

/** Wide tables scroll inside their own box; the page itself never does. */
async function expectNoSidewaysScroll(page: Page): Promise<void> {
  const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  expect(content).toBeLessThanOrEqual(screen);
}

test("the filters unfold on a phone and narrow the dashboard", async ({ page }) => {
  await open(page, "/", "Dashboard");
  await expectNoSidewaysScroll(page);
  const filters = page.getByRole("button", { name: /^Filters/ });
  await expect(filters).toHaveAttribute("aria-expanded", "false");
  await expect(page.getByRole("button", { name: "Electric", exact: true })).toBeHidden();

  await filters.tap();
  await expect(filters).toHaveAttribute("aria-expanded", "true");
  await page.getByRole("button", { name: "Electric", exact: true }).tap();
  await expect(page).toHaveURL(/fuel_type=electric/);
  await expect(filters).toHaveAccessibleName(/1 active/);
  await expectLoaded(page);
  await expectNoSidewaysScroll(page);
  await expectAccessible(page);
});

test("the alerts list fits on the screen", async ({ page }) => {
  await open(page, "/", "Dashboard");
  await page.getByRole("button", { name: "Alerts" }).tap();
  await expect(page.getByText("Nothing yet. Watch a brand from its page")).toBeInViewport({ ratio: 1 });
});

for (const [path, heading] of [
  ["/brands/velora", "Velora"],
  ["/compare", "Compare two groups"],
  ["/crosstab", "Crosstab"],
  ["/system", "System"],
]) {
  test(`${heading} fits a phone and is accessible`, async ({ page }) => {
    await open(page, path, heading);
    await expectNoSidewaysScroll(page);
    await expectAccessible(page);
  });
}
