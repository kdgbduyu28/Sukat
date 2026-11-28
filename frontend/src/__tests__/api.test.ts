import { afterEach, describe, expect, it, vi } from "vitest";
import { apiGet, UnauthorizedError } from "../api";

afterEach(() => vi.unstubAllGlobals());

describe("apiGet", () => {
  it("rejects with UnauthorizedError on 401", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 401 })));
    await expect(apiGet("/api/meta/", "stale-token")).rejects.toBeInstanceOf(UnauthorizedError);
  });

  it("sends the token and returns JSON", async () => {
    const fetchMock = vi.fn(async () => Response.json({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(apiGet("/api/meta/", "abc")).resolves.toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/meta/",
      expect.objectContaining({ headers: expect.objectContaining({ Authorization: "Token abc" }) }),
    );
  });
});

describe("login", () => {
  it("says wrong password only when the server rejects the credentials", async () => {
    const { login } = await import("../api");
    vi.stubGlobal("fetch", vi.fn(async () => Response.json({}, { status: 400 })));
    await expect(login("demo", "nope")).rejects.toThrow(/wrong username or password/i);
  });

  it("reports a server problem differently (finding #2)", async () => {
    const { login } = await import("../api");
    vi.stubGlobal("fetch", vi.fn(async () => new Response("", { status: 502 })));
    await expect(login("demo", "sukat-demo")).rejects.toThrow(/can't reach the server/i);
  });
});
