"""Fill the platform by running real workflows as the sample people. Nothing is written to the database directly.

The organisation "Northstar Retail Group" and every number about it are invented.
"""

import sys

import httpx

from tests.platform_client import Person

NORTHSTAR = (
    "Design an enterprise-wide identity architecture for Northstar Retail Group. We need phishing-resistant passwordless authentication for associates, customers, suppliers and partners; "
    "fine-grained authorization across APIs and applications; centralized identity governance; privileged access management; and secure identities for autonomous AI agents that act on behalf of named people. "
    "Our existing environment includes legacy LDAP, SAML applications, cloud workloads and modern APIs. "
    "Provide a target-state architecture, security assessment, migration strategy, and working reference implementation. "
    "We have 50,000 workforce identities, 2,000 stores, 10,000 suppliers and partners, and 500 applications. Store associates share handheld devices. No SMS. Data must stay in the region where it was collected."
)
POLICY = "Design an authorization framework for store and supplier APIs using RBAC, ABAC, least privilege and separation of duties."
PASSKEYS = "Design a phishing-resistant passwordless sign-in for retail associates using shared devices, personal mobile devices and corporate workstations."
SMS = "Review our login design: store associates use passwords with SMS codes as a fallback on shared devices, and administrators use the same method."
LEGACY = "Plan the migration of 60 legacy applications that use LDAP, SAML and custom sessions to a modern hybrid identity platform."
AGENTS = "Secure our AI agents please."
CONTOSO = "Design joiner, mover and leaver automation with SCIM provisioning and access reviews for 3,000 staff."


def main() -> None:
    maya, daniel, rosa, chris = (Person(n) for n in ("maya", "daniel", "rosa", "chris"))
    if maya.get("/architecture/requests") and "--again" not in sys.argv:
        sys.exit("This platform already has requests. Add --again to run the demonstration once more.")

    def approve(request_id: str, title: str) -> None:
        reply = daniel.decide(request_id, "approve", "Reviewed against the security baseline.")
        reply.raise_for_status()
        maya.wait(request_id, "completed")
        print(f"approved and built: {title}", flush=True)

    policy, sms, passkeys = maya.submit(POLICY), maya.submit(SMS), maya.submit(PASSKEYS)
    maya.wait(policy, "awaiting_approval", seconds=240)
    approve(policy, "API authorization")
    version = rosa.pending(policy, "promotion")["version"]
    reply: httpx.Response = rosa.post(f"/artifacts/versions/{version['version_id']}/promote", {"sha256": version["sha256"]})
    reply.raise_for_status()
    print(f"live policy: {rosa.get('/policies')['live']['policy_id']}", flush=True)

    maya.wait(sms, "awaiting_approval", seconds=240)
    daniel.decide(sms, "reject", "Administrators must not share the associates' method. Submit a separate design for administrators.").raise_for_status()
    maya.wait(sms, "rejected")
    print("rejected with reasons: login review", flush=True)

    maya.wait(passkeys, "awaiting_approval", seconds=240)
    print("waiting for a decision: passwordless sign-in", flush=True)

    northstar, legacy, agents = maya.submit(NORTHSTAR), maya.submit(LEGACY), maya.submit(AGENTS)
    chris.submit(CONTOSO)
    maya.wait(agents, "needs_input", seconds=240)
    print("waiting for answers: AI agents", flush=True)
    maya.wait(northstar, "awaiting_approval", seconds=300)
    approve(northstar, "Northstar target state")
    maya.wait(legacy, "awaiting_approval", seconds=240)
    print("waiting for a decision: legacy migration", flush=True)


if __name__ == "__main__":
    main()
