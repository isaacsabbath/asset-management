from .models import AuditLog


def audit_events(*, target=None, actor=None, limit=100):
    queryset = AuditLog.objects.select_related("actor", "content_type")
    if target is not None:
        queryset = queryset.filter(content_type__app_label=target._meta.app_label, content_type__model=target._meta.model_name, object_id=str(target.pk))
    if actor is not None:
        queryset = queryset.filter(actor=actor)
    return queryset.order_by("-occurred_at")[:limit]
