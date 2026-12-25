import { readFile } from "node:fs/promises";
import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Download, type Page } from "@playwright/test";
import { API_URL, WEB_URL } from "./env.ts";

export const test = base.extend<{ staysLocal: void }>({
  // Any request to another host is stopped, and fails the test.
  staysLocal: [
    async ({ context }, run) => {
      const outside: string[] = [];
      await context.route(
        (url) => url.protocol.startsWith("http") && ![WEB_URL, API_URL].includes(url.origin),
        (route) => {
          outside.push(route.request().url());
          return route.abort();
        },
      );
      await run();
      expect(outside, "requests to other hosts").toEqual([]);
    },
    { auto: true },
  ],
});

/** Start signed in as a new demo visitor (sign-in.spec.ts covers the buttons and the form). */
export async function signIn(page: Page): Promise<void> {
  const response = await page.request.post(`${API_URL}/api/auth/demo/`);
  expect(response.ok(), await response.text()).toBe(true);
  const { token } = (await response.json()) as { token: string };
  await page.addInitScript((value) => localStorage.setItem("sukat.token", value), token);
}

/** Every panel has its answer. */
export async function expectLoaded(page: Page): Promise<void> {
  await expect(page.getByText(/^(Loading|Updating)…/)).toHaveCount(0);
  await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
}

/** Go to a page as a fresh visit, and wait for it to finish loading. */
export async function open(page: Page, path: string, heading: string): Promise<void> {
  await page.goto(path);
  await expectPage(page, heading);
}

/** The page is the one named, has exactly one h1, and has finished loading. */
export async function expectPage(page: Page, heading: string): Promise<void> {
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading);
  await expect(page).toHaveTitle(`${heading} · Sukat`);
  await expectLoaded(page);
}

/** A dashboard panel by its title. */
export const panel = (page: Page, title: string) => page.getByRole("region", { name: title, exact: true });

/** WCAG 2.1 A and AA, as far as a machine can check them. */
export async function expectAccessible(page: Page): Promise<void> {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(violations.flatMap((v) => v.nodes.map((n) => `${v.id}: ${n.target.join(" ")} (${v.help})`))).toEqual([]);
}

/** A downloaded CSV's lines (no quoted line breaks in these files), without the byte-order mark. */
export async function csvLines(download: Download): Promise<string[]> {
  const text = await readFile(await download.path(), "utf8");
  return text.replace(/^\uFEFF/, "").trimEnd().split("\r\n");
}

export { expect };
