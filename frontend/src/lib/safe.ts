/** Accept only a path on this site, so a login link cannot send people elsewhere. */
export function safePath(value: string | null | undefined): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return "/";
  try {
    const url = new URL(value, "http://site.invalid");
    return url.origin === "http://site.invalid" && !url.pathname.startsWith("/api/") ? url.pathname + url.search : "/";
  } catch {
    return "/";
  }
}

/** State-changing calls must come from this site. */
export function sameOrigin(origin: string | null, publicUrl: string): boolean {
  return origin === new URL(publicUrl).origin;
}
