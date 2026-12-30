---
id: WEBAUTHN
title: W3C Web Authentication and FIDO2 (summary)
version: Level 3 summary 1
url: https://www.w3.org/TR/webauthn-3/
---
## Origin binding
The browser includes the origin in the signed data, and a credential works only for its own relying party. A look-alike site cannot obtain a usable signature.
## Shared devices and roaming authenticators
A roaming authenticator such as a security key or badge connects by USB, NFC or Bluetooth, so the credential travels with the person. A platform authenticator stays with the device and suits a personal, managed computer.
## User verification
User verification confirms the person locally with a PIN or biometric. The server must check the user verified flag instead of assuming it.
## Attestation
Attestation tells the server which model of authenticator created a credential. Enterprises can use it to accept only approved models.
