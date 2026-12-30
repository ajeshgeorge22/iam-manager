import { describe, expect, it } from "vitest";
import { ago, words } from "../src/lib/format";
import { safePath, sameOrigin } from "../src/lib/safe";

describe("safePath", () => {
  it.each(["/design?request=1", "/"])("keeps %s", (p) => expect(safePath(p)).toBe(p));
  it.each(["https://evil.test", "//evil.test", "/\\evil.test", "javascript:alert(1)", "/api/auth/logout", "", null, undefined])("replaces %s", (p) => expect(safePath(p)).toBe("/"));
});
describe("sameOrigin", () => {
  it("accepts only this site", () => {
    expect(sameOrigin("http://localhost:3000", "http://localhost:3000")).toBe(true);
    for (const other of [null, "null", "http://localhost:3001", "https://localhost:3000", "http://localhost:3000.evil.test"]) expect(sameOrigin(other, "http://localhost:3000")).toBe(false);
  });
});
describe("text helpers", () => {
  it("writes readable labels", () => {
    expect(words("sod_rules")).toBe("SoD rules");
    expect(words("scim_mappings")).toBe("SCIM mappings");
    expect(ago("2026-01-01T00:00:00Z", Date.parse("2026-01-01T00:01:00Z"))).toBe("1 minute ago");
    expect(ago("2026-01-08T00:00:00Z", Date.parse("2026-01-01T00:00:00Z"))).toBe("in 7 days");
  });
});
