// Fixed local addresses, so a test can only ever talk to this machine. The
// ports differ from `make api` and `make web`, so both can run at once.
export const API_URL = "http://127.0.0.1:8031";
export const WEB_URL = "http://127.0.0.1:5191";

/** Emptied and refilled on every run: never the development database ("sukat"). */
export const DATABASE = "sukat_e2e";

/** The shared demo account every seed creates (backend/survey/seed.py); it's in the README too. */
export const DEMO = { username: "demo", password: "sukat-demo" };
