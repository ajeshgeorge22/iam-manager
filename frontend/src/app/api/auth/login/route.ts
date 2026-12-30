import { randomBytes } from "node:crypto";
import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";
import { client, oidc, REDIRECT } from "@/lib/oidc";
import { safePath } from "@/lib/safe";
import { cookieOptions, LOGIN_COOKIE, pack, redis } from "@/lib/session";

export async function GET(request: NextRequest) {
  const verifier = client.randomPKCECodeVerifier();
  const login = { verifier, state: client.randomState(), nonce: client.randomNonce(), next: safePath(request.nextUrl.searchParams.get("next")) };
  const id = randomBytes(24).toString("base64url");
  await (await redis()).set(`login:${id}`, pack(`login:${id}`, login), { expiration: { type: "EX", value: 600 } });
  (await cookies()).set(LOGIN_COOKIE, id, cookieOptions(600));
  const url = client.buildAuthorizationUrl(oidc(), {
    redirect_uri: REDIRECT, scope: "openid profile", state: login.state, nonce: login.nonce,
    code_challenge: await client.calculatePKCECodeChallenge(verifier), code_challenge_method: "S256",
  });
  return NextResponse.redirect(url);
}
