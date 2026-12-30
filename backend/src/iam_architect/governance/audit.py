import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from iam_architect.core.telemetry import current_trace_id
from iam_architect.db.models import AuditEvent


def record(
    session: AsyncSession,
    organization_id: uuid.UUID,
    *,
    actor_kind: str,
    actor: str,
    action: str,
    target_kind: str,
    target_id: object,
    decision: str = "done",
    **details: Any,
) -> None:
    """Add an audit event to the caller's transaction, so the action and its evidence commit together."""
    session.add(
        AuditEvent(
            organization_id=organization_id,
            actor_kind=actor_kind,
            actor=actor,
            action=action,
            target_kind=target_kind,
            target_id=str(target_id),
            decision=decision,
            details=details,
            trace_id=current_trace_id(),
        )
    )
