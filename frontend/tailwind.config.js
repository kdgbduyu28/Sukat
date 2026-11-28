/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class", // src/theme.ts adds "dark" to <html>
  theme: { extend: {} },
  plugins: [],
};
