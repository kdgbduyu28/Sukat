import { expect, expectPage, open, signIn, test } from "./fixtures.ts";

test.beforeEach(({ page }) => signIn(page));

test("the first Tab stop skips the menu", async ({ page }) => {
  await open(page, "/", "Dashboard");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
});

test("following a link moves focus to the new page", async ({ page }) => {
  await open(page, "/", "Dashboard");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Brands" }).press("Enter");
  await expectPage(page, "Brands");
  await expect(page.getByRole("main")).toBeFocused();
  await expect(page.getByRole("main")).toHaveAccessibleName("Brands");
});

test("the quick jump keeps its choice in sight and gives focus back", async ({ page }) => {
  await open(page, "/", "Dashboard");
  const opener = page.getByRole("button", { name: /^Go to…/ });
  await opener.press("Enter");
  const search = page.getByRole("combobox", { name: "Search" });
  await expect(search).toBeFocused();
  for (let i = 0; i < 11; i++) await page.keyboard.press("ArrowDown");
  const last = page.getByRole("option").last();
  await expect(last).toHaveAttribute("aria-selected", "true");
  await expect(last).toBeInViewport({ ratio: 0.9 });
  await page.keyboard.press("Tab");
  await expect(search).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(opener).toBeFocused();

  await page.keyboard.press("ControlOrMeta+k");
  await search.fill("no such thing");
  await expect(page.getByText("Nothing matches.")).toBeVisible();
  await search.fill("velora");
  await page.keyboard.press("Enter");
  await expectPage(page, "Velora");
  await expect(page.getByRole("main")).toBeFocused();
});

test("Escape closes the header's pop-ups and returns to their buttons", async ({ page }) => {
  await open(page, "/", "Dashboard");
  for (const name of ["Alerts", "☆ Save view"]) {
    const button = page.getByRole("button", { name });
    await button.press("Enter");
    await expect(button).toHaveAttribute("aria-expanded", "true");
    await page.keyboard.press("Escape");
    await expect(button).toHaveAttribute("aria-expanded", "false");
    await expect(button).toBeFocused();
  }
});
