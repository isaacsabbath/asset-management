from django.contrib.auth import get_user_model


def can_approve(user, target):
    if not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    from .models import ApprovalStep
    return ApprovalStep.objects.filter(
        content_type__app_label=target._meta.app_label,
        content_type__model=target._meta.model_name,
        object_id=str(target.pk),
        approver=user,
        status=ApprovalStep.Status.PENDING,
    ).exists()
