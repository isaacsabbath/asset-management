from django.contrib.contenttypes.models import ContentType
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models.signals import post_delete, post_save, pre_delete, pre_save
from django.dispatch import receiver
from django.apps import apps as current_apps

from .audit_context import current_actor
from .models import AuditLog

AUDITED_APPS = {"accounts", "organization", "catalog", "suppliers", "assets", "allocations", "inventory", "procurement", "maintenance", "verification", "finance", "licences", "reports"}


def _snapshot(instance):
    values = {}
    for field in instance._meta.concrete_fields:
        value = getattr(instance, field.attname, None)
        if hasattr(value, "name"):
            value = value.name
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        elif value is not None and not isinstance(value, (str, int, float, bool, list, dict)):
            value = str(value)
        values[field.name] = value
    return DjangoJSONEncoder().encode(values)


def _record(instance, action, before=None, after=None):
    if instance._meta.app_label not in AUDITED_APPS or isinstance(instance, AuditLog):
        return
    # Skip historical models during migrations
    if instance._meta.apps is not current_apps:
        return
    actor = current_actor()
    if not getattr(actor, "is_authenticated", False):
        actor = None
    content_type = ContentType.objects.get_for_model(instance, for_concrete_model=False)
    AuditLog.objects.create(
        actor=actor,
        action=action,
        content_type=content_type,
        object_id=str(instance.pk),
        summary=f"{instance._meta.verbose_name.title()} {action}: {instance}",
        before=before or {},
        after=after or {},
    )


@receiver(pre_save, dispatch_uid="eam_audit_capture_before")
def capture_before(sender, instance, **kwargs):
    if sender._meta.app_label not in AUDITED_APPS or not instance.pk:
        instance._eam_audit_before = None
        return
    # Skip historical models during migrations
    if sender._meta.apps is not current_apps:
        instance._eam_audit_before = None
        return
    try:
        old = sender.objects.get(pk=instance.pk)
    except sender.DoesNotExist:
        instance._eam_audit_before = None
    else:
        instance._eam_audit_before = _snapshot(old)


@receiver(post_save, dispatch_uid="eam_audit_after_save")
def record_save(sender, instance, created, **kwargs):
    if sender._meta.app_label not in AUDITED_APPS:
        return
    # Skip historical models during migrations
    if sender._meta.apps is not current_apps:
        return
    before_raw = getattr(instance, "_eam_audit_before", None)
    before = __import__("json").loads(before_raw) if before_raw else {}
    action = AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE
    _record(instance, action, before=before, after=__import__("json").loads(_snapshot(instance)))


@receiver(pre_delete, dispatch_uid="eam_audit_before_delete")
def capture_delete(sender, instance, **kwargs):
    if sender._meta.app_label in AUDITED_APPS:
        # Skip historical models during migrations
        if sender._meta.apps is not current_apps:
            return
        instance._eam_audit_delete_snapshot = __import__("json").loads(_snapshot(instance))


@receiver(post_delete, dispatch_uid="eam_audit_after_delete")
def record_delete(sender, instance, **kwargs):
    if sender._meta.app_label in AUDITED_APPS:
        # Skip historical models during migrations
        if sender._meta.apps is not current_apps:
            return
        _record(instance, AuditLog.Action.DELETE, before=getattr(instance, "_eam_audit_delete_snapshot", {}))
