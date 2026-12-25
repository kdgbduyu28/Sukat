import { DEMO } from "./env.ts";
import { expect, expectPage, test } from "./fixtures.ts";

test("one click opens the demo, and signing out closes it", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveTitle("Sign in · Sukat");
  await page.getByRole("button", { name: "Try the demo" }).click();
  await expectPage(page, "Dashboard");

  await page.reload();
  await expectPage(page, "Dashboard");

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Try the demo" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Try the demo" })).toBeVisible();
});

test("an account signs in with a password, and a wrong one is announced", async ({ page }) => {
  await page.goto("/brands");
  await page.getByText("Sign in with an account").click();
  await page.getByLabel("Username").fill(DEMO.username);
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText("Wrong username or password.");

  await page.getByLabel("Password").fill(DEMO.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  // Signing in keeps the page that was asked for.
  await expectPage(page, "Brands");
});

test("a server that can't be reached is announced", async ({ page }) => {
  await page.route(/\/api\/auth\/demo\/$/, (route) => route.abort());
  await page.goto("/");
  await page.getByRole("button", { name: "Try the demo" }).click();
  await expect(page.getByRole("alert")).toContainText("Can't reach the server right now.");
});
