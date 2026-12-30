import { describe, expect, it } from "vitest";
import { unsafeSettings } from "../src/lib/check";
import { seal, unseal } from "../src/lib/seal";

const key = "k".repeat(48);
describe("sealed sessions", () => {
  it("opens only with the same key, purpose and content", () => {
    const box = seal("token", "session:a", key);
    expect(box).not.toContain("token");
    expect(unseal(box, "session:a", key)).toBe("token");
    expect(unseal(box, "session:b", key)).toBeNull();
    expect(unseal(box, "session:a", "x".repeat(48))).toBeNull();
    expect(unseal(box.slice(0, -2) + (box.endsWith("AA") ? "BB" : "AA"), "session:a", key)).toBeNull();
    expect(unseal('{"accessToken":"plain"}', "session:a", key)).toBeNull();
  });
  it("never writes the same text twice in the same way", () => expect(seal("t", "p", key)).not.toBe(seal("t", "p", key)));
});
describe("settings", () => {
  const good = { ENVIRONMENT: "production", SESSION_KEY: key, PUBLIC_URL: "https://a", OIDC_ISSUER: "https://b", OIDC_INTERNAL_URL: "https://b", API_URL: "https://api:8000", REDIS_URL: "rediss://r", WEB_CLIENT_SECRET: "s" };
  it("accepts a complete production configuration", () => expect(unsafeSettings(good)).toEqual([]));
  it.each(["PUBLIC_URL", "OIDC_ISSUER", "OIDC_INTERNAL_URL", "API_URL", "REDIS_URL"])("refuses unencrypted %s", (name) => expect(unsafeSettings({ ...good, [name]: "http://x" })).toHaveLength(1));
  it("always needs a session key", () => expect(unsafeSettings({})).toHaveLength(1));
});
