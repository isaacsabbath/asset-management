from django.contrib.auth.backends import BaseBackend

from .models import UserRole


class RolePermissionsBackend(BaseBackend):
    """Grant explicitly mapped Django permissions through active EAM role assignments."""

    def authenticate(self, request, **credentials):
        return None

    def get_user_permissions(self, user_obj, obj=None):
        if obj is not None or not getattr(user_obj, "is_authenticated", False):
            return set()
        return set(
            UserRole.objects.filter(
                user=user_obj,
                is_active=True,
                role__is_active=True,
            ).values_list("role__permissions__content_type__app_label", "role__permissions__codename")
        )

    def get_group_permissions(self, user_obj, obj=None):
        return set()

    def get_all_permissions(self, user_obj, obj=None):
        if obj is not None or not getattr(user_obj, "is_authenticated", False):
            return set()
        permissions = set()
        for app_label, codename in self.get_user_permissions(user_obj):
            permissions.add(f"{app_label}.{codename}")
        return permissions

    def has_perm(self, user_obj, perm, obj=None):
        return perm in self.get_all_permissions(user_obj, obj=obj)
