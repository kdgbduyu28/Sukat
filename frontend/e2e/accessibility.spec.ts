import { expect, expectAccessible, open, panel, signIn, test } from "./fixtures.ts";

const PAGES = [
  { path: "/", heading: "Dashboard" },
  { path: "/insights", heading: "Insights" },
  { path: "/market", heading: "Market" },
  { path: "/brands", heading: "Brands" },
  { path: "/brands/velora", heading: "Velora" },
  { path: "/versus", heading: "Head to head" },
  { path: "/compare", heading: "Compare two groups" },
  { path: "/crosstab", heading: "Crosstab" },
  { path: "/switching", heading: "Loyalty and switching" },
  { path: "/comments", heading: "Comments" },
  { path: "/saved", heading: "Saved views" },
  { path: "/data", heading: "Data dictionary" },
  { path: "/developers", heading: "Use the API" },
  { path: "/system", heading: "System" },
];

for (const colorScheme of ["light", "dark"] as const) {
  test.describe(colorScheme, () => {
    test.use({ colorScheme });

    test("the public pages are accessible", async ({ page }) => {
      await page.goto("/");
      await expect(page.getByRole("heading", { level: 1 })).toHaveText("Sukat");
      await page.getByText("Sign in with an account").click();
      await expectAccessible(page);

      await page.getByRole("link", { name: "How it works" }).click();
      await expect(page.getByRole("heading", { level: 1 })).toHaveText("How it works");
      await expect(page).toHaveTitle("How it works · Sukat");
      await expect(page.getByRole("main")).toBeVisible();
      await expectAccessible(page);
    });

    for (const { path, heading } of PAGES) {
      test(`${heading} is accessible`, async ({ page }) => {
        await signIn(page);
        await open(page, path, heading);
        await expect(page.locator("html")).toHaveClass(colorScheme === "dark" ? /\bdark\b/ : /^(?!.*\bdark\b)/);
        await expectAccessible(page);
      });
    }

    test("tables, filters in use, pop-ups and the quick jump are accessible", async ({ page }) => {
      await signIn(page);
      await open(page, "/?fuel_type=electric&weighted=true", "Dashboard");
      for (const title of ["NPS by month", "Breakdown", "Brand funnel"]) {
        await panel(page, title).getByRole("button", { name: `Show ${title} as a table` }).click();
      }
      await page.getByRole("button", { name: "Alerts" }).click();
      await expectAccessible(page);
      await page.keyboard.press("Escape");
      await page.getByRole("button", { name: "☆ Save view" }).click();
      await expectAccessible(page);
      await page.keyboard.press("Escape");
      await page.getByRole("button", { name: /^Go to…/ }).click();
      await expect(page.getByRole("dialog", { name: "Go to" })).toBeVisible();
      await expectAccessible(page);
    });

    test("a chosen comment theme is accessible", async ({ page }) => {
      await signIn(page);
      await open(page, "/comments?theme=range&q=charging", "Comments");
      await expect(page.getByRole("button", { name: /^Range and charging/ })).toHaveAttribute("aria-pressed", "true");
      await expectAccessible(page);
    });
  });
}
