import { expect, expectLoaded, expectPage, open, panel, signIn, test } from "./fixtures.ts";

test.beforeEach(({ page }) => signIn(page));

test("a brand page shows its big change, a rival, an alert switch and notes", async ({ page }) => {
  await open(page, "/brands/velora", "Velora");
  // The generated data halves Velora's consideration from December 2025.
  const drop = panel(page, "What changed").getByRole("listitem").filter({ hasText: /^2025-12Consideration/ });
  await expect(drop).toContainText("▼");
  await expect(drop).toContainText("significant");

  const nps = panel(page, "NPS by month");
  await nps.getByLabel("Compare with another brand").selectOption("lumen");
  await expect(nps.getByRole("img", { name: /chart/i })).toHaveAccessibleName(/Velora: .* Lumen: /);
  await nps.getByRole("button", { name: "Show NPS by month as a table" }).click();
  await expect(nps.getByRole("cell", { name: "Lumen" }).first()).toBeVisible();

  await page.getByRole("button", { name: "☆ Watch" }).click();
  await expect(page.getByRole("button", { name: "★ Watching" })).toBeVisible();

  const notes = panel(page, "Notes");
  await notes.getByRole("textbox", { name: "Note" }).fill("Price rise");
  await notes.getByRole("button", { name: "Add note" }).click();
  await notes.getByRole("button", { name: "Delete note: Price rise" }).click();
  await expect(notes.getByRole("listitem")).toHaveCount(0);
  await expect(notes.getByRole("textbox", { name: "Note" })).toBeFocused();
});

test("two groups are compared, from a ready-made pair or by hand", async ({ page }) => {
  await open(page, "/compare", "Compare two groups");
  const table = page.getByRole("region", { name: "Differences by brand" });
  await expect(table.getByRole("row")).toHaveCount(21); // the heading and 20 brands

  const preset = page.getByRole("button", { name: "Electric vs petrol drivers" });
  await preset.click();
  await expect(preset).toHaveAttribute("aria-pressed", "true");
  await expectLoaded(page);
  await expect(panel(page, "Consideration, A against B").getByRole("img", { name: /chart/i })).toHaveAccessibleName(/Lumen: [\d.]+% against [\d.]+%/);

  const edit = page.getByRole("button", { name: /^Edit Group A/ });
  await expect(edit).toHaveAttribute("aria-expanded", "false");
  await edit.click();
  await expect(edit).toHaveAttribute("aria-expanded", "true");
  await panel(page, "Edit Group A").getByRole("button", { name: "London", exact: true }).click();
  await expect(page).toHaveURL(/region%3Dlondon/);
  await expect(preset).toHaveAttribute("aria-pressed", "false");
});

test("the crosstab takes another question across", async ({ page }) => {
  await open(page, "/crosstab", "Crosstab");
  const table = page.getByRole("region", { name: "Crosstab table" });
  await expect(table.getByRole("columnheader", { name: "London" })).toBeVisible();
  await page.getByLabel("Columns").selectOption("fuel_type");
  await expect(table.getByRole("columnheader", { name: "Electric" })).toBeVisible();
  await expect(table.getByRole("rowheader", { name: "65+" })).toBeVisible();
});

test("comments are searched and narrowed", async ({ page }) => {
  await open(page, "/comments", "Comments");
  const comments = panel(page, "What people say");
  await comments.getByLabel("Search comments").fill("charging");
  await expect(page).toHaveURL(/q=charging/);
  await expect(comments.getByText(/best matches first/)).toBeVisible();
  await expect(comments.locator("mark").first()).toHaveText(/^charg/i);
  const detractors = comments.getByRole("button", { name: /^Detractors/ });
  await detractors.click();
  await expect(detractors).toHaveAttribute("aria-pressed", "true");
  await expect(page).toHaveURL(/sentiment=detractor/);
});

test("picking a brand head to head keeps focus on the menu", async ({ page }) => {
  await open(page, "/versus", "Head to head");
  const first = page.getByRole("combobox", { name: "First brand" });
  await first.focus();
  await first.selectOption("arden");
  await expect(page).toHaveURL(/a=arden/);
  await expect(page.getByRole("columnheader", { name: "Arden" })).toBeVisible();
  await expect(first).toBeFocused();
});

test("a view is saved, renamed, opened and deleted", async ({ page }) => {
  await open(page, "/crosstab?metric=nps", "Crosstab");
  await page.getByRole("button", { name: "☆ Save view" }).click();
  await page.getByLabel("Name this view").fill("NPS by age");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("button", { name: "✓ Saved" })).toBeFocused();

  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Saved" }).click();
  await expectPage(page, "Saved views");
  await page.getByRole("button", { name: "Rename NPS by age" }).click();
  await page.getByLabel("View name").fill("NPS crosstab");
  await page.getByRole("main").getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("button", { name: "Rename NPS crosstab" })).toBeFocused();

  await page.getByRole("link", { name: /^NPS crosstab/ }).click();
  await expect(page).toHaveURL("/crosstab?metric=nps");
  await page.goBack();
  await expectPage(page, "Saved views");

  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Delete NPS crosstab" }).click();
  await expect(page.getByText("Nothing saved yet.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Saved views" })).toBeFocused();
});

test("an unknown page and an unknown brand say so", async ({ page }) => {
  await open(page, "/nowhere", "Page not found");
  await open(page, "/brands/nope", "Brand not found");
  await page.getByRole("link", { name: "See all brands" }).click();
  await expectPage(page, "Brands");
});
