import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "./api.js";

describe("account API", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("treats a missing session as a signed-out account", async () => {
    fetch.mockResolvedValue({ status: 401 });

    await expect(api.account()).resolves.toBeNull();
    expect(fetch).toHaveBeenCalledWith(
      "/api/account/me",
      expect.objectContaining({ credentials: "include" }),
    );
  });

  it("sends registration credentials with cookies enabled", async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({ id: 7, email: "researcher@example.org" }),
    });

    await expect(api.register({
      email: "researcher@example.org",
      password: "StrongPass123!",
    })).resolves.toEqual({ id: 7, email: "researcher@example.org" });
    expect(fetch).toHaveBeenCalledWith(
      "/api/auth/register",
      expect.objectContaining({
        method: "POST",
        credentials: "include",
      }),
    );
  });
});
