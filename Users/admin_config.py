from django.contrib.admin.apps import AdminConfig


class EAMAdminConfig(AdminConfig):
    default_site = "Users.admin_site.EAMAdminSite"
