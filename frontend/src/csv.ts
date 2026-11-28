/** Build and save CSV files in the browser (for chart data the page already has). */
import { saveBlob } from "./api";

type Cell = string | number | boolean | null | undefined;

function cell(value: Cell): string {
  if (value === null || value === undefined) return "";
  let text = String(value);
  // A cell starting with = + - @ is run as a formula by spreadsheet apps
  // ("CSV injection"); a leading apostrophe makes it plain text. Negative
  // numbers are safe and stay numbers.
  if (/^[=+\-@]/.test(text) && typeof value !== "number") text = `'${text}`;
  // Quote anything with a comma, quote or line break; double inner quotes.
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

export function toCsv(rows: Cell[][]): string {
  return rows.map((row) => row.map(cell).join(",")).join("\r\n") + "\r\n";
}

export function downloadCsv(filename: string, rows: Cell[][]) {
  // The byte-order mark makes Excel read the file as UTF-8 (en dashes, "–").
  saveBlob(new Blob(["﻿", toCsv(rows)], { type: "text/csv;charset=utf-8" }), filename);
}

export function slugify(text: string): string {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}
