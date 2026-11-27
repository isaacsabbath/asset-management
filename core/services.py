from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, transaction

from .models import AuditLog, NumberSequence


def next_number(*, key, prefix="", padding=6):
    """Return the next number for key while serializing concurrent callers."""
    with transaction.atomic():
        try:
            sequence = NumberSequence.objects.select_for_update().get(key=key)
        except NumberSequence.DoesNotExist:
            try:
                # The savepoint contains a possible concurrent first insert.
                with transaction.atomic():
                    sequence = NumberSequence.objects.create(
                        key=key,
                        prefix=prefix,
                        padding=padding,
                        next_value=1,
                    )
            except IntegrityError:
                sequence = NumberSequence.objects.select_for_update().get(key=key)
        value = sequence.next_value
        sequence.next_value = value + 1
        sequence.prefix = prefix or sequence.prefix
        sequence.padding = padding
        sequence.save(update_fields=["next_value", "prefix", "padding"])
        return f"{sequence.prefix}{value:0{sequence.padding}d}"


def audit(*, actor, action, target, summary, before=None, after=None):
    content_type = ContentType.objects.get_for_model(target, for_concrete_model=False) if target is not None else None
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        content_type=content_type,
        object_id=str(target.pk) if target is not None and target.pk else "",
        summary=summary,
        before=before or {},
        after=after or {},
    )
