import { API_URL } from "./env.ts";
import { csvLines, expect, expectLoaded, expectPage, open, panel, signIn, test } from "./fixtures.ts";

test.beforeEach(({ page }) => signIn(page));

test("the dashboard opens with every chart described in words", async ({ page }) => {
  await open(page, "/", "Dashboard");
  const value = String.raw`-?[\d.]+ in 2024-12, -?[\d.]+ in 2026-11\.`;
  await expect(panel(page, "NPS by month").getByRole("img", { name: /chart/i })).toHaveAccessibleName(
    new RegExp(`^Line chart, NPS by month\\. Arden: ${value} Velora: ${value} Calder: ${value}$`),
  );
  await expect(panel(page, "Breakdown").getByRole("img", { name: /chart/i })).toHaveAccessibleName(/would consider it, by age\. 18–24: [\d.]+%/);
  await expect(panel(page, "Brand funnel").getByRole("img", { name: /chart/i })).toHaveAccessibleName(/Velora: [\d.]+% aware, [\d.]+% would consider/);
});

test("a filter narrows the page, lives in the address and can be cleared", async ({ page }) => {
  await open(page, "/", "Dashboard");
  await page.getByRole("button", { name: "Electric", exact: true }).click();
  await expect(page).toHaveURL(/fuel_type=electric/);
  await expect(page.getByText(/^[\d,]+ people in the sample/)).toBeVisible();
  // The Fuel column of the first page of respondents.
  const fuels = panel(page, "Respondents").locator("tbody td:nth-child(6)");
  await expect(fuels).toHaveText(Array<string>(25).fill("Electric"));

  await page.reload();
  await expect(page.getByRole("button", { name: "Electric", exact: true })).toHaveAttribute("aria-pressed", "true");

  await page.getByRole("button", { name: "Clear all" }).click();
  await expect(page).not.toHaveURL(/fuel_type/);
  await expect(page.getByRole("button", { name: "Electric", exact: true })).toHaveAttribute("aria-pressed", "false");
  // The button is gone, but keyboard focus isn't lost with it.
  await expect(panel(page, "Filters")).toBeFocused();
});

test("changing the question redraws the breakdown, as a chart, a table and a CSV", async ({ page }) => {
  await open(page, "/", "Dashboard");
  const breakdown = panel(page, "Breakdown");
  await breakdown.getByLabel("Split by").selectOption("region");
  await expect(page).toHaveURL(/by=region/);
  await expect(breakdown.getByRole("img", { name: /chart/i })).toHaveAccessibleName(/by region\..* London: /);

  await breakdown.getByRole("button", { name: "Show Breakdown as a table" }).click();
  const table = breakdown.getByRole("region", { name: "Breakdown table" });
  await expect(table.getByRole("row")).toHaveCount(13); // the heading and 12 regions
  await expect(table.getByRole("columnheader", { name: "Region" })).toBeVisible();

  const downloading = page.waitForEvent("download");
  await breakdown.getByRole("button", { name: "Download Breakdown as CSV" }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toBe("sukat-breakdown.csv");
  const lines = await csvLines(download);
  expect(lines[0]).toBe("Region,Consider %,n");
  expect(lines).toHaveLength(13);

  await breakdown.getByLabel("Metric").selectOption("nps");
  await expect(table.getByRole("columnheader", { name: "NPS" })).toBeVisible();
});

test("brands come off and go on the trend chart", async ({ page }) => {
  await open(page, "/", "Dashboard");
  const trend = panel(page, "NPS by month");
  await trend.getByRole("button", { name: /^Arden.*remove from chart/ }).click();
  await expect(trend.getByRole("img", { name: /chart/i })).not.toHaveAccessibleName(/Arden:/);
  const add = trend.getByLabel("Add a brand to the chart");
  await expect(add).toBeFocused();
  await add.selectOption("lumen");
  await expect(trend.getByRole("img", { name: /chart/i })).toHaveAccessibleName(/Lumen: -?\d/);
});

test("the funnel's table reaches a brand page from the keyboard", async ({ page }) => {
  await open(page, "/?fuel_type=electric", "Dashboard");
  const funnel = panel(page, "Brand funnel");
  await funnel.getByRole("button", { name: "Show Brand funnel as a table" }).click();
  await funnel.getByRole("link", { name: "Velora" }).press("Enter");
  await expect(page).toHaveURL(/\/brands\/velora\?.*fuel_type=electric/);
  await expectPage(page, "Velora");
  await expect(page.getByRole("main")).toBeFocused();
});

test("respondents export as CSV, with the filters applied", async ({ page }) => {
  await open(page, "/?age_band=18-24", "Dashboard");
  const respondents = panel(page, "Respondents");
  const downloading = page.waitForEvent("download");
  await respondents.getByRole("button", { name: "Export CSV" }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toBe("sukat-respondents.csv");
  await expect(respondents.getByRole("status")).toHaveText("Saved.");

  const [header, ...rows] = await csvLines(download);
  expect(header).toBe("id,wave,age,gender,region,fuel,drives,nps,satisfaction");
  expect(rows.length).toBeGreaterThan(100);
  expect(new Set(rows.map((row) => row.split(",")[2]))).toEqual(new Set(["18–24"]));
});

test("a panel that fails says so, and the others still draw", async ({ page }) => {
  await page.route(/\/api\/metrics\/funnel\//, (route) =>
    route.fulfill({ status: 500, headers: { "access-control-allow-origin": "*" }, json: { detail: "broken on purpose" } }),
  );
  await open(page, "/", "Dashboard");
  await expect(panel(page, "Brand funnel").getByRole("alert")).toContainText("Couldn't load this panel.");
  await expect(panel(page, "NPS by month").getByRole("img", { name: /chart/i })).toBeVisible();
});

test("nobody matching isn't claimed before the answer arrives", async ({ page }) => {
  let answer = () => {};
  const held = new Promise<void>((resolve) => (answer = resolve));
  await page.route(/\/api\/metrics\/funnel\//, async (route) => {
    await held;
    await route.continue();
  });
  await page.goto("/");
  const funnel = panel(page, "Brand funnel");
  await expect(funnel.getByRole("status")).toHaveText("Updating…");
  await expect(funnel.getByText("Nobody matches these filters.")).toHaveCount(0);
  answer();
  await expect(funnel.getByRole("img", { name: /chart/i })).toBeVisible();
});

test("an API that's down is announced", async ({ page }) => {
  await page.route(`${API_URL}/api/meta/`, (route) =>
    route.fulfill({ status: 503, headers: { "access-control-allow-origin": "*" }, json: {} }),
  );
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("Couldn't reach the API.");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Dashboard");
});

test("dark mode is remembered", async ({ page }) => {
  await open(page, "/", "Dashboard");
  await page.getByRole("button", { name: "Switch to dark mode" }).click();
  await expect(page.locator("html")).toHaveClass(/\bdark\b/);
  await page.reload();
  await expectLoaded(page);
  await expect(page.getByRole("button", { name: "Switch to light mode" })).toBeVisible();
});
