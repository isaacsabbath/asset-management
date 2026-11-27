from django.conf import settings
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.core.validators import MinValueValidator
from .managers import UserManager


class Role(models.Model):
    class Meta:
        ordering = ["name"]

    code = models.SlugField(max_length=50, unique=True)
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_system = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    permissions = models.ManyToManyField("auth.Permission", blank=True, related_name="eam_roles")

    def __str__(self):
        return self.name


class UserRole(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="role_assignments")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="user_assignments")
    department = models.ForeignKey("organization.Department", on_delete=models.SET_NULL, null=True, blank=True, related_name="user_role_assignments")
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="roles_assigned")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "role", "department"], name="users_unique_user_role_scope")]
        indexes = [models.Index(fields=["user", "is_active"], name="users_user_role_active_idx")]

    def __str__(self):
        return f"{self.user} — {self.role}"


class ApprovalLimit(models.Model):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="approval_limits")
    department = models.ForeignKey("organization.Department", on_delete=models.CASCADE, null=True, blank=True, related_name="approval_limits")
    currency = models.CharField(max_length=3, default="USD")
    maximum_amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(0)])
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["role", "department", "currency"], name="users_unique_approval_limit")]

    def __str__(self):
        return f"{self.role} — {self.currency} {self.maximum_amount}"


# Create your models here.

class User(AbstractBaseUser, PermissionsMixin):
    class RoleChoices(models.TextChoices):
        SUPER_ADMIN = "super_admin", "Super Admin"
        ASSET_ADMINISTRATOR = "asset_administrator", "Asset Administrator"
        ASSET_OFFICER = "asset_officer", "Asset Officer"
        IT_SUPPORT = "it_support", "IT Support"
        PROCUREMENT_OFFICER = "procurement_officer", "Procurement Officer"
        FINANCE_OFFICER = "finance_officer", "Finance Officer"
        APPROVER = "approver", "Approver"
        EMPLOYEE = "employee", "Employee"
        AUDITOR = "auditor", "Auditor"

    username = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    department = models.CharField(max_length=100)
    role = models.CharField(
        max_length=50,
        choices=RoleChoices.choices,
        default=RoleChoices.EMPLOYEE,
    )
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username", "department", "role"]

    def __str__(self):
        return self.username
