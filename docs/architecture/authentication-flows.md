# Authentication flows

Shared-device sign-in is the hardest case in retail, so it is the reference flow. On a shared device the credential must travel with the person, not stay on the device.

<!-- diagram: 06-authentication-sequence -->
```mermaid
sequenceDiagram
  autonumber
  actor A as Store associate
  participant D as Shared store device
  participant W as Store app (BFF)
  participant K as Keycloak
  participant P as Inventory API
  A->>D: Tap badge or security key
  D->>W: Open app
  W->>K: Authorization request, code + PKCE, requested acr
  K->>D: WebAuthn challenge, user verification required
  D->>A: Prompt for touch and PIN or biometric
  A->>D: Verify
  D->>K: Signed assertion bound to origin
  K->>K: Check signature, origin, UV flag, acr policy
  alt Assertion or acr check fails
    K-->>D: Deny, no password fallback
  else Verified
    K-->>W: Authorization code
    W->>K: Exchange code with PKCE verifier
    K-->>W: Short-lived tokens, kept server side
    W-->>D: HttpOnly session cookie bound to this shift
    D->>W: View stock
    W->>P: Access token, audience = inventory-api
    P->>P: Validate issuer, audience, expiry, signature
    P-->>W: Data
  end
  Note over D,W: Sign out on badge removal, idle limit or shift end
```
<!-- /diagram -->

| Population | Primary method | Assurance | Recovery |
|---|---|---|---|
| Store associate, shared device | FIDO2 security key or badge | AAL2; AAL3 only if key and process qualify | Manager-witnessed re-enrolment plus a temporary pass |
| Corporate, managed laptop | Platform passkey plus security key backup | AAL2 | Second registered authenticator, then help-desk identity proofing |
| Privileged administrator | Device-bound hardware key | AAL3 target | In-person or supervised re-proofing |
| Customer | Synced passkey | AAL2 where user verification is confirmed | Verified contact plus risk checks and a waiting period |
| Supplier and partner | Their own identity provider, or a passkey | Stated in the federation agreement | Handled by the partner organisation |

NIST SP 800-63B-4 allows synced passkeys at AAL2 and prohibits them at AAL3, because AAL3 needs a non-exportable key. A design-rule check enforces this.

## What the lab shows

Demo A runs this in a real browser against Keycloak:

| Step | Result |
|---|---|
| A new colleague registers a passkey after a one-time password | One passkey on the security key |
| The password session opens the store data | Refused, a passkey is required |
| Sign-in with the passkey | The token says `acr: phishing_resistant` |
| The passkey is used from a look-alike address | The browser refuses |
| The device is used without fingerprint, face or PIN | No sign-in |

The supplier portal shows SAML for an older application. Recovery and device handling are part of the generated designs, not of the lab.
