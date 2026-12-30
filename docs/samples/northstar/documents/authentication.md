# Authentication

Phishing-resistant sign-in for every population. On shared devices the credential travels with the person, and recovery is as strong as sign-in.

## Recommendations

### AUT-1 Give store associates a FIDO2 badge with a PIN instead of a passkey stored on the shared device.

A shared device must not hold personal credentials, and the badge works on any till.

Answers: BR-01, BR-02, BR-06, BR-07. Evidence: NIST-800-63B-4.

### AUT-2 Require device-bound keys for administrators and allow synced passkeys only up to AAL2.

AAL3 needs a private key that cannot be exported, which a synced passkey cannot offer.

Answers: BR-02, BR-04. Evidence: NIST-800-63B-4.

### AUT-3 Use only authorization code with PKCE for people, and remove the implicit and password flows.

Those flows expose tokens or passwords and are advised against by current best practice.

Answers: BR-06, TR-01, TR-03. Evidence: assumption.

## Sign-in on a shared device

```mermaid
sequenceDiagram
  actor A as Associate
  participant D as Shared device
  participant I as Identity provider
  participant S as Store API
  A->>D: Tap badge
  D->>I: Start sign-in with PKCE
  I->>D: WebAuthn challenge
  A->>D: Enter PIN
  D->>I: Signed assertion
  I->>D: Short-lived token
  D->>S: Request with token
  S-->>D: Stock for this store
  A->>D: Remove badge
  D->>I: End session
```

## Risks

| title | impact | likelihood | mitigation |
|---|---|---|---|
| Recovery becomes the easiest way in | high | medium | Witnessed recovery, rate limits, alerts to the account owner |
| Badge shared between associates | medium | medium | PIN per badge, idle limit, spot checks |

## Methods

| recovery | assurance | fallbacks | credential | population | how it works | idle minutes | shared device | session max minutes |
|---|---|---|---|---|---|---|---|---|
| Manager-witnessed re-enrolment with a one-time pass valid for 15 minutes | AAL2 |  | security_key | Store associates on shared devices | The associate taps a FIDO2 badge and enters a PIN. The key never leaves the badge, so nothing personal stays on the device. Removing the badge ends the session. | 10 | True | 600 |
| Second registered authenticator, then help-desk identity proofing | AAL2 | second_registered_authenticator | platform_passkey | Corporate staff on managed laptops | A passkey bound to the laptop is unlocked by biometric or PIN. A security key is registered as a backup on day one. | 60 | False | 720 |
| Supervised in-person re-proofing | AAL3 | second_registered_authenticator | security_key | Privileged administrators | A device-bound hardware key with user verification, used only from a managed device. | 15 | False | 240 |
| Verified contact, risk checks and a waiting period before sensitive actions | AAL2 |  | synced_passkey | Customers | A passkey synced by the customer's own platform, with user verification checked on every sign-in. | 60 | False | 1440 |
| Handled by the partner organisation; sponsors confirm the person | AAL2 | passkey | partner_federation | Suppliers and partners | Partners sign in at their own provider. Small suppliers without one use a passkey here. | 30 | False | 480 |

## Decisions

| key | value | reason |
|---|---|---|
| access_token_minutes | 5 | Short enough that ending a session takes effect quickly. |

## Federation

| notes | party | protocol |
|---|---|---|
| Authorization code with PKCE | New web and mobile applications | OIDC |
| Signed assertions through the broker, short validity, audience restriction | Legacy and partner applications | SAML 2.0 |

## Assumptions

- Associates can carry a badge
- Tills support NFC or USB readers

## Lost device

- Associate reports the loss; the manager disables the badge
- All sessions and tokens for that credential end
- A replacement is enrolled with a witness, and both events are audited

## Oauth flows

- authorization_code_pkce
- client_credentials
- token_exchange

## Device trust

- Managed devices prove enrolment with a device certificate
- Shared devices run in kiosk mode and clear state between users
- Personal phones never reach administrative functions

## Open questions

- How are shifts recorded, so that sessions can end with the shift?
