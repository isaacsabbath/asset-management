from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from core.models import TimeStampedModel


class Role(TimeStampedModel):
    code = models.SlugField(max_length=50, unique=True)
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_system = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    permissions = models.ManyToManyField("auth.Permission", blank=True, related_name="eam_roles")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class UserRole(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="role_assignments")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="user_assignments")
    department = models.ForeignKey("organization.Department", on_delete=models.SET_NULL, null=True, blank=True, related_name="user_role_assignments")
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="roles_assigned")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "role", "department"], name="accounts_unique_user_role_scope")]
        indexes = [models.Index(fields=["user", "is_active"], name="accounts_user_role_active_idx")]

    def __str__(self):
        return f"{self.user} — {self.role}"


class ApprovalLimit(TimeStampedModel):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="approval_limits")
    department = models.ForeignKey("organization.Department", on_delete=models.CASCADE, null=True, blank=True, related_name="approval_limits")
    currency = models.CharField(max_length=3, default="USD")
    maximum_amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(0)])
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["role", "department", "currency"], name="accounts_unique_approval_limit")]

    def __str__(self):
        return f"{self.role} — {self.currency} {self.maximum_amount}"
