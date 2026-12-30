import "server-only";
import { createHash, randomBytes } from "node:crypto";
import { cookies } from "next/headers";
import { createClient } from "redis";
import { client, oidc, PUBLIC_URL } from "./oidc";
import { seal, unseal } from "./seal";

export type Session = { accessToken: string; refreshToken?: string; idToken?: string; expiresAt: number };

const MAX_AGE = 8 * 3600;
const secure = PUBLIC_URL.startsWith("https:");
// With the __Host- prefix, a browser accepts the cookie only over HTTPS and only from this exact host.
const COOKIE = secure ? "__Host-iam_session" : "iam_session";
export const LOGIN_COOKIE = secure ? "__Host-iam_login" : "iam_login";
const SECRET = process.env.SESSION_KEY ?? "";

export const pack = (key: string, value: unknown) => seal(JSON.stringify(value), key, SECRET);
export function unpack<T>(key: string, stored: unknown): T | null {
  const text = stored ? unseal(String(stored), key, SECRET) : null;
  return text ? (JSON.parse(text) as T) : null;
}

async function connect() {
  const c = createClient({ url: process.env.REDIS_URL });
  c.on("error", (e: Error) => console.error("redis", e.message));
  await c.connect();
  return c;
}
let connecting: ReturnType<typeof connect> | undefined;
export const redis = () => (connecting ??= connect());

/** Redis holds a hash of the cookie and encrypted tokens, so reading Redis does not let anyone act as a person. */
const keyOf = (id: string) => `session:${createHash("sha256").update(id).digest("hex")}`;

export const cookieOptions = (maxAge: number) => ({ httpOnly: true, sameSite: "lax" as const, secure, path: "/", maxAge });

export async function createSession(session: Session) {
  const id = randomBytes(32).toString("base64url");
  await (await redis()).set(keyOf(id), pack(keyOf(id), session), { expiration: { type: "EX", value: MAX_AGE } });
  (await cookies()).set(COOKIE, id, cookieOptions(MAX_AGE));
}

export async function endSession(): Promise<Session | null> {
  const jar = await cookies();
  const id = jar.get(COOKIE)?.value;
  if (!id) return null;
  const stored = await (await redis()).getDel(keyOf(id));
  jar.delete({ name: COOKIE, path: "/", secure });
  return unpack<Session>(keyOf(id), stored);
}

/** Returns a session with a usable access token, refreshing it when needed. */
export async function getSession(): Promise<Session | null> {
  const id = (await cookies()).get(COOKIE)?.value;
  if (!id) return null;
  const store = await redis();
  const key = keyOf(id);
  const read = async () => unpack<Session>(key, await store.get(key));
  const session = await read();
  if (!session || session.expiresAt > Date.now() + 15_000) return session;
  if (!session.refreshToken) return null;

  // Several requests can arrive together. One refreshes, the others wait for its result.
  const mine = await store.set(`${key}:lock`, "1", { condition: "NX", expiration: { type: "EX", value: 10 } });
  if (!mine) {
    for (let i = 0; i < 20; i++) {
      await new Promise((r) => setTimeout(r, 150));
      const now = await read();
      if (!now || now.expiresAt > Date.now() + 15_000) return now;
    }
    return null;
  }
  try {
    const tokens = await client.refreshTokenGrant(oidc(), session.refreshToken);
    const next: Session = {
      accessToken: tokens.access_token,
      refreshToken: tokens.refresh_token ?? session.refreshToken,
      idToken: tokens.id_token ?? session.idToken,
      expiresAt: Date.now() + (tokens.expires_in ?? 60) * 1000,
    };
    await store.set(key, pack(key, next), { expiration: "KEEPTTL" });
    return next;
  } catch {
    await store.del(key);
    return null;
  } finally {
    await store.del(`${key}:lock`);
  }
}
