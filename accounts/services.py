from django.db import transaction

from .models import Role, UserRole

ROLE_SEEDS = (
    ("super_admin", "Super Admin"),
    ("asset_administrator", "Asset Administrator"),
    ("asset_officer", "Asset Officer"),
    ("it_support", "IT Support"),
    ("procurement_officer", "Procurement Officer"),
    ("finance_officer", "Finance Officer"),
    ("approver", "Approver"),
    ("employee", "Employee"),
    ("auditor", "Auditor"),
)


@transaction.atomic
def seed_system_roles():
    """Idempotently create the role records matching the existing account role codes."""
    return [Role.objects.update_or_create(code=code, defaults={"name": name, "is_system": True})[0] for code, name in ROLE_SEEDS]


@transaction.atomic
def assign_role(*, user, role_code, actor=None, department=None):
    role = Role.objects.get(code=role_code, is_active=True)
    assignment, created = UserRole.objects.get_or_create(
        user=user,
        role=role,
        department=department,
        defaults={"assigned_by": actor, "is_active": True},
    )
    if not created and not assignment.is_active:
        assignment.is_active = True
        assignment.assigned_by = actor
        assignment.save(update_fields=["is_active", "assigned_by", "updated_at"])
    return assignment
