import { describe, expect, it } from "vitest";
import { toCsv } from "../csv";

describe("toCsv", () => {
  it("quotes commas, quotes and line breaks", () => {
    expect(toCsv([["a,b", 'say "hi"', "two\nlines"]])).toBe('"a,b","say ""hi""","two\nlines"\r\n');
  });

  it("defuses formula-looking text but keeps negative numbers", () => {
    expect(toCsv([["=1+1", "@cmd", -12.5, null]])).toBe("'=1+1,'@cmd,-12.5,\r\n");
  });
});

describe("formatBytes", () => {
  it("picks a readable unit", async () => {
    const { formatBytes } = await import("../components/SystemPage");
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(240_123_456)).toBe("229 MB");
    expect(formatBytes(1.5 * 1024 ** 3)).toBe("1.5 GB");
  });
});
