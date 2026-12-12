from uuid import UUID

from sqlalchemy.orm import Session

from app.models.admin import AdminAuditEvent


def record_event(db: Session, actor_id: UUID, action: str, resource: str, resource_id: UUID | None = None,
                 *, reason: str | None = None, outcome: str = "success") -> None:
    db.add(AdminAuditEvent(
        actor_id=actor_id, action=action, resource=resource, resource_id=resource_id,
        reason=reason, outcome=outcome,
    ))
