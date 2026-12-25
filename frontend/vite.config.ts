/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // The browser talks only to Vite; Vite forwards /api to Django. Same
    // origin for the browser, so no CORS setup is needed in development.
    proxy: {
      "/api": "http://localhost:8000",
      "/static": "http://localhost:8000", // Swagger UI + admin assets
      "/admin": "http://localhost:8000",
    },
  },
  test: {
    include: ["src/**/*.test.{ts,tsx}"], // e2e/ holds Playwright tests
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
  },
});
