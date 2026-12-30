"""Who is calling, and may they do this? Tokens are checked here; permission comes from OPA."""

import asyncio
import time
import uuid
from dataclasses import dataclass
from typing import Annotated, Any

import jwt
import structlog
from fastapi import Depends, Request
from sqlalchemy import delete, select, text

from iam_architect.api.problems import Problem
from iam_architect.core import events, opa, tls
from iam_architect.core.config import settings
from iam_architect.db.models import Organization, User, UserRole
from iam_architect.db.session import system_session, tenant_session
from iam_architect.governance import audit

log = structlog.get_logger()
ROLES = {"architect", "security_reviewer", "release_manager", "platform_admin", "auditor"}


@dataclass(frozen=True)
class Principal:
    id: uuid.UUID
    organization_id: uuid.UUID
    organization: str
    username: str
    name: str
    roles: tuple[str, ...]


_keys: jwt.PyJWKClient | None = None


def _decode(token: str) -> dict[str, Any]:
    global _keys
    cfg = settings()
    if _keys is None:
        _keys = jwt.PyJWKClient(cfg.oidc_jwks_url, cache_keys=True, lifespan=300, timeout=5, ssl_context=tls.context())
    return jwt.decode(
        token, _keys.get_signing_key_from_jwt(token).key, algorithms=["RS256", "ES256", "PS256"],
        audience=cfg.oidc_audience, issuer=cfg.oidc_issuer, leeway=5,
        options={"require": ["exp", "iat", "iss", "aud", "sub"]},
    )


async def current_user(request: Request) -> Principal:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise Problem(401, "Sign in to continue")
    try:
        claims = await asyncio.to_thread(_decode, token)
    except jwt.PyJWKClientConnectionError as exc:
        raise Problem(503, "The identity provider cannot be reached") from exc
    except jwt.PyJWTError as exc:
        log.info("token_rejected", reason=type(exc).__name__)
        raise Problem(401, "Your session is not valid") from exc
    if claims.get("typ") != "Bearer" or not claims.get("org"):
        raise Problem(401, "Your session is not valid")
    principal = await _load(claims)
    if not await events.within_limit(f"calls:{principal.id}", settings().calls_per_minute, 60):
        raise Problem(429, "Too many requests", "Wait a minute and try again.")
    structlog.contextvars.bind_contextvars(user=principal.username, organization=principal.organization)
    return principal


# Everything in a Principal comes from the verified token, except the ids. The database copy of name and roles is only
# for display, so refreshing it once a minute is enough. A changed token has a different key and is stored at once.
_known: dict[tuple[Any, ...], tuple[float, Principal]] = {}


async def _load(claims: dict[str, Any]) -> Principal:
    key = (claims["org"], claims["sub"], claims.get("name"), claims.get("preferred_username"), tuple(sorted(claims.get("realm_access", {}).get("roles", []))))
    found = _known.get(key)
    if found and found[0] > time.monotonic():
        return found[1]
    principal = await _store(claims)
    if len(_known) > 5000:
        _known.clear()
    _known[key] = (time.monotonic() + 60, principal)
    return principal


async def _store(claims: dict[str, Any]) -> Principal:
    async with system_session() as session:
        org = await session.scalar(select(Organization).where(Organization.slug == claims["org"]))
    if org is None:
        raise Problem(403, "Your organisation is not registered")
    roles = tuple(sorted(ROLES & set(claims.get("realm_access", {}).get("roles", []))))
    username = str(claims.get("preferred_username", claims["sub"]))
    name = str(claims.get("name") or username)
    async with tenant_session(org.id) as session:
        # A page sends several calls at once. On a first sign-in, only one of them may create the person.
        await session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:s))"), {"s": f"user:{claims['sub']}"})
        user = await session.scalar(select(User).where(User.subject == claims["sub"]))
        if user is None:
            user = User(organization_id=org.id, subject=claims["sub"], username=username, display_name=name)
            session.add(user)
            await session.flush()
        elif user.display_name != name:
            user.display_name = name
        stored = set(await session.scalars(select(UserRole.role).where(UserRole.user_id == user.id)))
        if stored != set(roles):
            await session.execute(delete(UserRole).where(UserRole.user_id == user.id))
            session.add_all(UserRole(organization_id=org.id, user_id=user.id, role=r) for r in roles)
        return Principal(user.id, org.id, org.slug, username, name, roles)


CurrentUser = Annotated[Principal, Depends(current_user)]


async def authorize(user: Principal, action: str, resource: dict[str, Any] | None = None) -> None:
    """Raise unless OPA allows the action. Refused attempts at sensitive actions are audited."""
    resource = {"organization_id": str(user.organization_id), **(resource or {})}
    decision = await opa.decide(
        "platform/authz/decision",
        {
            "subject": {"kind": "user", "id": str(user.id), "roles": list(user.roles), "organization_id": str(user.organization_id)},
            "action": action,
            "resource": resource,
        },
    )
    if decision.allow:
        return
    if not action.endswith(".read"):
        async with tenant_session(user.organization_id) as session:
            audit.record(session, user.organization_id, actor_kind="user", actor=user.username, action=action,
                         target_kind="resource", target_id=resource.get("id", "-"), decision="denied", reasons=decision.reasons)
    raise Problem(403, "You cannot do this", "; ".join(decision.reasons), decision.reasons)


def needs(action: str) -> Any:
    async def check(user: CurrentUser) -> Principal:
        await authorize(user, action)
        return user

    return Depends(check)
