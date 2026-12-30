import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";
import { client, oidc, PUBLIC_URL } from "@/lib/oidc";
import { createSession, LOGIN_COOKIE, redis, unpack } from "@/lib/session";

export async function GET(request: NextRequest) {
  const jar = await cookies();
  const id = jar.get(LOGIN_COOKIE)?.value;
  jar.delete({ name: LOGIN_COOKIE, path: "/", secure: PUBLIC_URL.startsWith("https:") });
  type Login = { verifier: string; state: string; nonce: string; next: string };
  const login = id ? unpack<Login>(`login:${id}`, await (await redis()).getDel(`login:${id}`)) : null;
  if (!login) return NextResponse.redirect(`${PUBLIC_URL}/login?error=expired`);
  try {
    const url = new URL(request.nextUrl.pathname + request.nextUrl.search, PUBLIC_URL);
    const tokens = await client.authorizationCodeGrant(oidc(), url, { pkceCodeVerifier: login.verifier, expectedState: login.state, expectedNonce: login.nonce });
    await createSession({ accessToken: tokens.access_token, refreshToken: tokens.refresh_token, idToken: tokens.id_token, expiresAt: Date.now() + (tokens.expires_in ?? 60) * 1000 });
    return NextResponse.redirect(`${PUBLIC_URL}${login.next}`);
  } catch (error) {
    console.error("sign-in failed", error instanceof Error ? error.message : "unknown");
    return NextResponse.redirect(`${PUBLIC_URL}/login?error=failed`);
  }
}
