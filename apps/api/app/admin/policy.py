from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.admin import AdminAssignment
from app.models.identity import Account, AccountStatus

ROLE_PERMISSIONS = {
    "administrator": frozenset({
        "metrics", "accounts", "accounts.email", "accounts.manage", "verification", "reports", "reports.sensitive", "catalog",
    }),
    "moderator": frozenset({"reports", "accounts", "accounts.discipline"}),
    "support": frozenset({"accounts"}),
    "verifier": frozenset({"verification"}),
    "editor": frozenset({"catalog", "content.edit"}),
    "analyst": frozenset({"metrics"}),
}
OWNER_PERMISSIONS = frozenset().union(*ROLE_PERMISSIONS.values(), {"roles", "audit", "operations", "accounts.erase", "content.edit"})


@dataclass(frozen=True)
class AdminAccess:
    role: str | None = None
    permissions: frozenset[str] = frozenset()

    def allows(self, permission: str) -> bool:
        return permission in self.permissions


def resolve_access(db: Session, account: Account | None) -> AdminAccess:
    if account is None or account.status != AccountStatus.ACTIVE:
        return AdminAccess()
    if account.email_normalized in settings.account_admins:
        return AdminAccess("superadministrator", OWNER_PERMISSIONS)
    assignment = db.get(AdminAssignment, account.id)
    if assignment is None or assignment.scope != "platform":
        return AdminAccess()
    return AdminAccess(assignment.role, ROLE_PERMISSIONS.get(assignment.role, frozenset()))
