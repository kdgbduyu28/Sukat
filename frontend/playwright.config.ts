import { defineConfig, devices } from "@playwright/test";
import { API_URL, DATABASE, WEB_URL } from "./e2e/env.ts";

const api = new URL(API_URL);
const web = new URL(WEB_URL);

/** Everything that could point somewhere else is set here, whatever the shell or a .env file says. */
const apiEnv = {
  DATABASE_URL: "", // empty: Django uses the SUKAT_DB_* values below
  SUKAT_DB_HOST: "localhost",
  SUKAT_DB_PORT: process.env.SUKAT_DB_PORT ?? "5434",
  SUKAT_DB_NAME: DATABASE,
  SUKAT_DB_USER: "sukat",
  SUKAT_DB_PASSWORD: "sukat",
  SUKAT_DEBUG: "1",
  SUKAT_SECRET_KEY: "e2e-only-not-a-secret",
  SUKAT_ALLOWED_HOSTS: api.hostname,
  // Two origins, as in production: without this the browser refuses the answers.
  SUKAT_CORS_ORIGINS: WEB_URL,
  SUKAT_RATE_IP: "100000/min",
  SUKAT_RATE_DEMO: "100000/min",
};

export default defineConfig({
  testDir: "./e2e",
  // Every test signs in as its own visitor and the survey data is read-only.
  fullyParallel: true,
  workers: process.env.CI ? 2 : undefined,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  timeout: 45_000,
  expect: { timeout: 10_000 },
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: { baseURL: WEB_URL, trace: "retain-on-failure", locale: "en-GB", timezoneId: "Europe/London" },
  projects: [
    { name: "desktop", testIgnore: "phone.spec.ts", use: { ...devices["Desktop Chrome"] } },
    { name: "phone", testMatch: "phone.spec.ts", use: { ...devices["Pixel 7"], viewport: { width: 375, height: 812 } } },
  ],
  webServer: [
    {
      // 12,000 respondents, 500 a month: seeded in seconds, and always the same.
      command: [
        "uv run python manage.py migrate --noinput",
        "uv run python manage.py seed_survey --respondents 12000",
        `uv run gunicorn config.wsgi --bind ${api.host} --workers 1 --threads 8`,
      ].join(" && "),
      cwd: "../backend",
      env: apiEnv,
      url: `${API_URL}/api/health/`,
      timeout: 180_000,
      reuseExistingServer: false,
    },
    {
      // The real build, in a folder of its own so it can't be deployed by mistake.
      command: `npx vite build --outDir dist-e2e && npx vite preview --outDir dist-e2e --host ${web.hostname} --port ${web.port} --strictPort`,
      env: { VITE_API_URL: API_URL },
      url: WEB_URL,
      timeout: 120_000,
      reuseExistingServer: false,
    },
  ],
});
