from django.db import migrations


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


def seed_roles(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    UserRole = apps.get_model("accounts", "UserRole")
    User = apps.get_model("Users", "User")

    roles = {}
    for code, name in ROLE_SEEDS:
        role, _ = Role.objects.using(schema_editor.connection.alias).get_or_create(
            code=code,
            defaults={"name": name, "is_system": True, "is_active": True},
        )
        roles[code] = role

    for user in User.objects.using(schema_editor.connection.alias).all().iterator():
        code = user.role if user.role in roles else "employee"
        UserRole.objects.using(schema_editor.connection.alias).get_or_create(
            user_id=user.pk,
            role_id=roles[code].pk,
            department_id=None,
            defaults={"is_active": True},
        )


def unseed_roles(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    Role.objects.using(schema_editor.connection.alias).filter(is_system=True).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
        ("Users", "0003_alter_user_role"),
    ]

    operations = [migrations.RunPython(seed_roles, unseed_roles)]
