/** Reasons why this configuration must not serve real people. Empty means it may start. */
export function unsafeSettings(env: Record<string, string | undefined>): string[] {
  const found: string[] = [];
  if ((env.SESSION_KEY ?? "").length < 32) found.push("SESSION_KEY must have at least 32 characters");
  if (env.ENVIRONMENT !== "production") return found;
  for (const name of ["PUBLIC_URL", "OIDC_ISSUER", "OIDC_INTERNAL_URL", "API_URL"]) if (!env[name]?.startsWith("https://")) found.push(`${name} must use https`);
  if (!env.REDIS_URL?.startsWith("rediss://")) found.push("REDIS_URL must use rediss");
  if (!env.WEB_CLIENT_SECRET) found.push("WEB_CLIENT_SECRET is missing");
  return found;
}
