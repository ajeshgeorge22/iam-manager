---
id: KEYCLOAK
title: Keycloak capabilities used in the lab (summary)
version: 26.8 summary 1
url: https://www.keycloak.org/documentation
---
## Protocols
Keycloak supports OpenID Connect, OAuth 2.0 and SAML 2.0, and can broker other identity providers.
## Passkeys and step-up
WebAuthn passwordless sign-in supports passkeys. Authentication flows can map levels of authentication to the acr claim, so an application can ask for a stronger sign-in.
## Token exchange
Standard token exchange is supported for exchanging internal tokens. Some related features are in preview and should not be relied on in production.
