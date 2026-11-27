from django.contrib import admin

from .models import ApprovalStep, AuditLog, DocumentReference, NumberSequence


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Read-only: the audit trail must never be edited or deleted from the admin."""

    list_display = ("occurred_at", "actor", "action", "summary", "content_type", "object_id")
    list_filter = ("action", "content_type")
    search_fields = ("summary", "object_id", "actor__email")
    date_hierarchy = "occurred_at"
    list_select_related = ("actor", "content_type")
    list_per_page = 50

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in self.model._meta.fields]


@admin.register(ApprovalStep)
class ApprovalStepAdmin(admin.ModelAdmin):
    list_display = ("content_type", "object_id", "sequence", "approver", "status", "decision_at")
    list_filter = ("status", "content_type")
    search_fields = ("object_id", "approver__email", "approver__username")
    autocomplete_fields = ("approver",)
    list_select_related = ("approver", "content_type")
    readonly_fields = ("created_at", "updated_at")


@admin.register(DocumentReference)
class DocumentReferenceAdmin(admin.ModelAdmin):
    list_display = ("original_name", "content_type", "object_id", "size_bytes", "uploaded_by", "uploaded_at")
    list_filter = ("content_type",)
    search_fields = ("original_name", "description", "object_id")
    autocomplete_fields = ("uploaded_by",)
    list_select_related = ("uploaded_by", "content_type")
    readonly_fields = ("size_bytes", "uploaded_at", "created_at", "updated_at")


@admin.register(NumberSequence)
class NumberSequenceAdmin(admin.ModelAdmin):
    """Lowering ``next_value`` can cause duplicate numbers, so the key is locked once created."""

    list_display = ("key", "prefix", "next_value", "padding")
    search_fields = ("key", "prefix")

    def get_readonly_fields(self, request, obj=None):
        return ("key",) if obj else ()
