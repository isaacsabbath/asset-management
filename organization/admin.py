from django.contrib import admin

from .models import Department, EmployeeProfile, Location


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "parent", "manager", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "code")
    autocomplete_fields = ("parent", "manager")
    list_select_related = ("parent", "manager")
    readonly_fields = ("created_at", "updated_at")


@admin.register(EmployeeProfile)
class EmployeeProfileAdmin(admin.ModelAdmin):
    list_display = ("employee_number", "user", "department", "job_title", "status", "hired_on")
    list_filter = ("status", "department")
    search_fields = ("employee_number", "user__email", "user__username", "job_title")
    autocomplete_fields = ("user", "department", "manager")
    list_select_related = ("user", "department")
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        ("Identity", {"fields": ("user", "employee_number", "job_title", "phone")}),
        ("Employment", {"fields": ("department", "manager", "status", "hired_on", "exit_date")}),
        ("Audit trail", {"fields": ("created_at", "updated_at")}),
    )


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "parent", "department", "is_active")
    list_filter = ("is_active", "department")
    search_fields = ("name", "code", "address")
    autocomplete_fields = ("parent", "department")
    list_select_related = ("parent", "department")
    readonly_fields = ("created_at", "updated_at")
