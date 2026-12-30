import "server-only";
import * as client from "openid-client";

const PUBLIC = process.env.OIDC_ISSUER ?? "";
// The browser reaches Keycloak on localhost; this server reaches it on the container network.
const INTERNAL = process.env.OIDC_INTERNAL_URL ?? "";
export const PUBLIC_URL = process.env.PUBLIC_URL ?? "http://localhost:3000";
export const REDIRECT = `${PUBLIC_URL}/api/auth/callback`;

let config: client.Configuration | undefined;

export function oidc(): client.Configuration {
  if (!config) {
    const at = (base: string, path: string) => `${base}/protocol/openid-connect/${path}`;
    config = new client.Configuration(
      {
        issuer: PUBLIC,
        authorization_endpoint: at(PUBLIC, "auth"),
        end_session_endpoint: at(PUBLIC, "logout"),
        token_endpoint: at(INTERNAL, "token"),
        jwks_uri: at(INTERNAL, "certs"),
        code_challenge_methods_supported: ["S256"],
      },
      "iam-architect-web",
      process.env.WEB_CLIENT_SECRET,
    );
    // Lab only: traffic stays on this machine. A deployment uses HTTPS and removes this line.
    client.allowInsecureRequests(config);
  }
  return config;
}

export { client };
