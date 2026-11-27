ROLE_PERMISSION_CODES = {
    "assets.add_asset": {"super_admin", "asset_administrator", "asset_officer"},
    "assets.change_asset": {"super_admin", "asset_administrator", "asset_officer"},
    "assets.view_asset": {"super_admin", "asset_administrator", "asset_officer", "it_support", "procurement_officer", "finance_officer", "approver", "auditor"},
    "assets.allocate_asset": {"super_admin", "asset_administrator", "asset_officer"},
    "assets.transfer_asset": {"super_admin", "asset_administrator", "asset_officer"},
    "assets.dispose_asset": {"super_admin", "asset_administrator"},
    "assets.verify_asset": {"super_admin", "asset_administrator", "asset_officer", "auditor"},
    "assets.view_asset_financials": {"super_admin", "asset_administrator", "finance_officer", "auditor"},
    "finance.view_assetfinancial": {"super_admin", "asset_administrator", "finance_officer", "auditor"},
    "finance.change_assetfinancial": {"super_admin", "finance_officer"},
    "maintenance.add_maintenancerecord": {"super_admin", "it_support", "asset_officer"},
    "maintenance.change_maintenancerecord": {"super_admin", "it_support"},
    "procurement.add_purchaserequisition": {"super_admin", "procurement_officer", "employee"},
    "procurement.approve_purchaserequisition": {"super_admin", "approver"},
    "procurement.change_lpo": {"super_admin", "procurement_officer"},
    "inventory.add_stockmovement": {"super_admin", "asset_officer", "procurement_officer"},
    "licences.add_licenceassignment": {"super_admin", "it_support"},
    "licences.change_licenceassignment": {"super_admin", "it_support"},
}


def has_role_or_permission(user, permission):
    if not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser or user.has_perm(permission):
        return True
    role_codes = ROLE_PERMISSION_CODES.get(permission, set())
    if not role_codes:
        return False
    from .models import UserRole
    return UserRole.objects.filter(user=user, is_active=True, role__is_active=True, role__code__in=role_codes).exists()


def require_role_or_permission(user, permission):
    from django.core.exceptions import PermissionDenied
    if not has_role_or_permission(user, permission):
        raise PermissionDenied(f"Missing permission or role for {permission}.")
