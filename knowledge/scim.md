---
id: SCIM
title: SCIM 2.0 provisioning, RFC 7643 and RFC 7644 (summary)
version: 2015-09 summary 1
url: https://www.rfc-editor.org/rfc/rfc7644
---
## Purpose
SCIM defines a schema for users and groups and an HTTP API for creating, changing and removing them, so identity changes can be automated between systems.
## Joiner, mover and leaver
A joiner is a create request, a mover is a patch of attributes and group membership, and a leaver sets active to false. Deactivation normally comes before deletion, to keep evidence.
## Identifiers
The externalId attribute carries the identifier used by the source system, such as an employee number, so records can be matched without relying on names or email addresses.
