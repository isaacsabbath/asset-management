import logging
import secrets
import string

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.urls import reverse

from .models import ApprovalLimit, Role, User, UserRole
from .smtp_service import send_temporary_password_email


logger = logging.getLogger(__name__)


def generate_temporary_password(length=14):
    alphabet = string.ascii_letters + string.digits + "!@#$%"
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(length))
        if (
            any(character.islower() for character in password)
            and any(character.isupper() for character in password)
            and any(character.isdigit() for character in password)
            and any(character in "!@#$%" for character in password)
        ):
            return password


class UserAdminForm(forms.ModelForm):
    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(render_value=False),
        help_text="Leave blank to automatically generate and email a temporary password for a new user.",
    )

    class Meta:
        model = User
        fields = (
            "username",
            "email",
            "department",
            "role",
            "password",
            "is_active",
            "is_staff",
            "is_superuser",
            "must_change_password",
            "groups",
            "user_permissions",
        )

    def clean_password(self):
        raw_password = self.cleaned_data.get("password")
        if not raw_password and not self.instance.pk:
            raw_password = generate_temporary_password()
        if raw_password:
            try:
                validate_password(raw_password, user=self.instance)
            except ValidationError as error:
                raise forms.ValidationError(error.messages) from error
        return raw_password

    def save(self, commit=True):
        user = super().save(commit=False)
        raw_password = self.cleaned_data.get("password")
        if raw_password:
            user.set_password(raw_password)
        elif self.instance.pk:
            user.password = User.objects.get(pk=self.instance.pk).password
        if commit:
            user.save()
        return user


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    form = UserAdminForm
    list_display = ("username", "email", "department", "role", "is_active", "is_staff", "is_superuser")
    list_filter = ("role", "department", "is_active", "is_staff", "is_superuser")
    search_fields = ("username", "email", "department")
    ordering = ("email",)
    filter_horizontal = ("groups", "user_permissions")
    fieldsets = (
        ("Account", {"fields": ("username", "email", "password")}),
        ("Organization", {"fields": ("department", "role")}),
        ("Access and security", {"fields": ("is_active", "is_staff", "is_superuser", "must_change_password", "groups", "user_permissions")}),
    )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)

        if not change:
            temporary_password = form.cleaned_data["password"]
            frontend_base_url = getattr(settings, "FRONTEND_BASE_URL", "").rstrip("/")
            login_url = (
                f"{frontend_base_url}/login/"
                if frontend_base_url
                else request.build_absolute_uri(reverse("login"))
            )
            try:
                send_temporary_password_email(
                    recipient=obj.email,
                    full_name=obj.username,
                    temporary_password=temporary_password,
                    login_url=login_url,
                )
                self.message_user(
                    request,
                    f"Temporary password sent to {obj.email}.",
                    level=messages.SUCCESS,
                )
            except Exception:
                logger.exception("Temporary password email failed for %s", obj.email)
                obj.is_active = False
                obj.save(update_fields=["is_active"])
                self.message_user(
                    request,
                    "The account was disabled because its temporary password could not be emailed.",
                    level=messages.ERROR,
                )


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "is_system", "is_active")
    list_filter = ("is_system", "is_active")
    search_fields = ("name", "code")
    filter_horizontal = ("permissions",)

    def get_prepopulated_fields(self, request, obj=None):
        # Only suggest a code for new roles; a role's code is stable afterwards.
        return {} if obj else {"code": ("name",)}

    def get_readonly_fields(self, request, obj=None):
        return ("code",) if obj and obj.is_system else ()

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.is_system:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(UserRole)
class UserRoleAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "department", "is_active", "valid_from", "valid_until")
    list_filter = ("is_active", "role", "department")
    search_fields = ("user__email", "user__username", "role__name")
    autocomplete_fields = ("user", "role", "department", "assigned_by")
    list_select_related = ("user", "role", "department")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ApprovalLimit)
class ApprovalLimitAdmin(admin.ModelAdmin):
    list_display = ("role", "department", "currency", "maximum_amount", "is_active")
    list_filter = ("is_active", "currency", "role")
    search_fields = ("role__name", "department__name")
    autocomplete_fields = ("role", "department")
    list_select_related = ("role", "department")
    readonly_fields = ("created_at", "updated_at")
