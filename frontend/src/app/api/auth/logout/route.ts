import { NextResponse, type NextRequest } from "next/server";
import { client, oidc, PUBLIC_URL } from "@/lib/oidc";
import { sameOrigin } from "@/lib/safe";
import { endSession } from "@/lib/session";

export async function POST(request: NextRequest) {
  if (!sameOrigin(request.headers.get("origin"), PUBLIC_URL)) return new NextResponse(null, { status: 403 });
  const session = await endSession();
  const target = session?.idToken
    ? client.buildEndSessionUrl(oidc(), { id_token_hint: session.idToken, post_logout_redirect_uri: `${PUBLIC_URL}/login` }).href
    : `${PUBLIC_URL}/login`;
  return NextResponse.redirect(target, 303);
}
