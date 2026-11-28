import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";

beforeEach(() => localStorage.setItem("sukat.token", "expired-token"));
afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("App", () => {
  it("goes back to the sign-in screen when the token is rejected", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 401 })));
    render(<App />);
    expect(await screen.findByRole("button", { name: /try the demo/i })).toBeInTheDocument();
    expect(localStorage.getItem("sukat.token")).toBeNull();
  });

  it("shows the sign-in screen when there is no token", () => {
    localStorage.clear();
    render(<App />);
    expect(screen.getByRole("button", { name: /try the demo/i })).toBeInTheDocument();
  });

  it("signs in to the demo in one click", async () => {
    localStorage.clear();
    const fetchMock = vi.fn(async (url: string) =>
      url.endsWith("/api/auth/demo/") ? Response.json({ token: "demo-token" }) : new Response("{}", { status: 401 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: /try the demo/i }));
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/auth/demo/", { method: "POST" }));
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/meta/", expect.anything()));
  });

  it("shows How it works without signing in", () => {
    localStorage.clear();
    window.history.pushState(null, "", "/about");
    render(<App />);
    expect(screen.getByRole("heading", { name: /how it works/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /try the demo/i })).toBeNull();
    window.history.pushState(null, "", "/");
  });
});
