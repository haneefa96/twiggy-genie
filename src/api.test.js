import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, getToken, setToken } from "./api";

function makeStorage() {
  const entries = new Map();
  return {
    getItem: (key) => entries.has(key) ? entries.get(key) : null,
    setItem: (key, value) => entries.set(key, String(value)),
    removeItem: (key) => entries.delete(key),
    clear: () => entries.clear(),
  };
}

beforeEach(() => {
  vi.stubGlobal("localStorage", makeStorage());
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("API client", () => {
  it("adds bearer auth and encodes search parameters", async () => {
    setToken("test-token");
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ restaurants: [], count: 0 }),
      { status: 200, headers: { "Content-Type": "application/json" } }
    ));
    vi.stubGlobal("fetch", fetchMock);

    await api.searchRestaurants({
      city: "New Delhi",
      diet: "veg",
      max_price_band: 2,
      cuisine: "",
    });

    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("city=New+Delhi"),
      expect.objectContaining({ headers: expect.objectContaining({ Authorization: "Bearer test-token" }) })
    );
    expect(getToken()).toBe("test-token");
  });

  it("returns backend validation details as errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ detail: "Cart is empty. Add items to cart first." }),
      { status: 400, headers: { "Content-Type": "application/json" } }
    )));

    await expect(api.previewOrder("cart-1")).rejects.toThrow("Cart is empty. Add items to cart first.");
  });

  it("surfaces network failures without success-shaped fallbacks", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(api.listOrders()).rejects.toThrow("Failed to fetch");
  });

  it("does not send a stale bearer token or signal session expiry during login", async () => {
    setToken("expired-token");
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ detail: "Invalid email or password" }),
      { status: 401, headers: { "Content-Type": "application/json" } }
    ));
    vi.stubGlobal("fetch", fetchMock);
    const unauthorized = vi.fn();
    window.addEventListener("twiggy:unauthorized", unauthorized);

    await expect(api.login("user@example.com", "wrong-password"))
      .rejects.toThrow("Invalid email or password");

    expect(fetchMock).toHaveBeenCalledWith("/api/auth/login", expect.objectContaining({
      method: "POST",
      headers: { "Content-Type": "application/json" },
    }));
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBeUndefined();
    expect(unauthorized).not.toHaveBeenCalled();
    window.removeEventListener("twiggy:unauthorized", unauthorized);
  });

  it("signals the app when a protected request rejects the stored token", async () => {
    setToken("expired-token");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ detail: "Invalid or expired token" }),
      { status: 401, headers: { "Content-Type": "application/json" } }
    )));
    const unauthorized = vi.fn();
    window.addEventListener("twiggy:unauthorized", unauthorized);

    await expect(api.getProfile()).rejects.toThrow("Invalid or expired token");

    expect(unauthorized).toHaveBeenCalledTimes(1);
    expect(fetch).toHaveBeenCalledWith("/api/profile", {
      headers: { Authorization: "Bearer expired-token" },
    });
    window.removeEventListener("twiggy:unauthorized", unauthorized);
  });

  it("calls the authenticated backend logout endpoint", async () => {
    setToken("valid-token");
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ message: "Logged out successfully" }),
      { status: 200, headers: { "Content-Type": "application/json" } }
    ));
    vi.stubGlobal("fetch", fetchMock);

    await expect(api.logout()).resolves.toEqual({ message: "Logged out successfully" });

    expect(fetchMock).toHaveBeenCalledWith("/api/auth/logout", {
      method: "POST",
      headers: { Authorization: "Bearer valid-token" },
    });
  });
});
