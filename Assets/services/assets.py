from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from Assets.models import (
    Asset,
    AssetActivity,
    AssetMovement,
    MaintenanceRecord,
    Stocktake,
    VerificationRecord,
)


class AssetOperationError(ValidationError):
    """Raised when an asset transition is not valid for its current state."""


def _require_permission(actor, permission):
    if actor is None or not actor.is_authenticated or not actor.has_perm(permission):
        raise PermissionDenied(f"You do not have permission to perform this asset operation ({permission}).")


def _activity(asset, actor, action, summary, details=None):
    AssetActivity.objects.create(
        asset=asset,
        actor=actor,
        action=action,
        summary=summary,
        details=details or {},
    )


def register_asset(*, asset, actor):
    _require_permission(actor, "Assets.add_asset")
    with transaction.atomic():
        asset.registered_by = actor
        asset.full_clean()
        asset.save()
        _activity(asset, actor, "asset_registered", f"Registered {asset.asset_tag}")
    return asset


def allocate_asset(*, asset_id, custodian, actor, notes=""):
    _require_permission(actor, "Assets.allocate_asset")
    if custodian is None or not custodian.is_active:
        raise AssetOperationError("Choose an active custodian.")

    with transaction.atomic():
        asset = Asset.objects.select_for_update().get(pk=asset_id)
        if asset.status != Asset.Status.AVAILABLE:
            raise AssetOperationError("Only available assets can be allocated.")

        old_location = asset.location
        asset.custodian = custodian
        asset.status = Asset.Status.ALLOCATED
        asset.full_clean()
        asset.save(update_fields=["custodian", "status", "updated_at"])
        AssetMovement.objects.create(
            asset=asset,
            movement_type=AssetMovement.MovementType.ALLOCATION,
            from_location=old_location,
            to_location=asset.location,
            to_custodian=custodian,
            notes=notes,
            performed_by=actor,
        )
        _activity(asset, actor, "asset_allocated", f"Allocated {asset.asset_tag} to {custodian}", {"custodian_id": custodian.pk})
    return asset


def transfer_asset(*, asset_id, actor, new_location=None, new_custodian=None, department=None, notes=""):
    _require_permission(actor, "Assets.transfer_asset")
    with transaction.atomic():
        asset = Asset.objects.select_for_update().get(pk=asset_id)
        if asset.status in {Asset.Status.MAINTENANCE, Asset.Status.RETIRED, Asset.Status.DISPOSED}:
            raise AssetOperationError("Assets under maintenance, retired, or disposed cannot be transferred.")
        if new_location is None and new_custodian is None and department is None:
            raise AssetOperationError("Provide a destination location, department, or custodian.")

        old_location = asset.location
        old_custodian = asset.custodian
        updates = []
        if new_location is not None:
            asset.location = new_location
            updates.append("location")
        if department is not None:
            asset.department = department
            updates.append("department")
        if new_custodian is not None:
            if not new_custodian.is_active:
                raise AssetOperationError("Choose an active custodian.")
            asset.custodian = new_custodian
            if asset.status == Asset.Status.AVAILABLE:
                asset.status = Asset.Status.ALLOCATED
                updates.append("status")
            updates.append("custodian")
        asset.full_clean()
        asset.save(update_fields=[*updates, "updated_at"])
        AssetMovement.objects.create(
            asset=asset,
            movement_type=AssetMovement.MovementType.TRANSFER,
            from_location=old_location,
            to_location=asset.location,
            from_custodian=old_custodian,
            to_custodian=asset.custodian,
            notes=notes,
            performed_by=actor,
        )
        _activity(asset, actor, "asset_transferred", f"Transferred {asset.asset_tag}", {
            "from_location_id": old_location.pk if old_location else None,
            "to_location_id": asset.location_id,
            "from_custodian_id": old_custodian.pk if old_custodian else None,
            "to_custodian_id": asset.custodian_id,
        })
    return asset


def return_asset(*, asset_id, actor, notes=""):
    _require_permission(actor, "Assets.allocate_asset")
    with transaction.atomic():
        asset = Asset.objects.select_for_update().get(pk=asset_id)
        if asset.status != Asset.Status.ALLOCATED or asset.custodian is None:
            raise AssetOperationError("Only allocated assets can be returned.")
        old_custodian = asset.custodian
        asset.custodian = None
        asset.status = Asset.Status.AVAILABLE
        asset.full_clean()
        asset.save(update_fields=["custodian", "status", "updated_at"])
        AssetMovement.objects.create(
            asset=asset,
            movement_type=AssetMovement.MovementType.RETURN,
            from_location=asset.location,
            to_location=asset.location,
            from_custodian=old_custodian,
            notes=notes,
            performed_by=actor,
        )
        _activity(asset, actor, "asset_returned", f"Returned {asset.asset_tag} from {old_custodian}")
    return asset


def start_maintenance(*, asset_id, summary, actor, maintenance_type=MaintenanceRecord.MaintenanceType.CORRECTIVE, scheduled_for=None, description="", record_id=None):
    _require_permission(actor, "Assets.manage_maintenance")
    with transaction.atomic():
        asset = Asset.objects.select_for_update().get(pk=asset_id)
        if asset.status in {Asset.Status.MAINTENANCE, Asset.Status.RETIRED, Asset.Status.DISPOSED}:
            raise AssetOperationError("This asset cannot enter maintenance from its current state.")
        prior_status = asset.status
        if record_id is not None:
            record = MaintenanceRecord.objects.select_for_update().get(pk=record_id, asset=asset)
            if record.status != MaintenanceRecord.Status.SCHEDULED:
                raise AssetOperationError("Only scheduled maintenance can be started.")
            record.status = MaintenanceRecord.Status.IN_PROGRESS
            record.asset_status_before = prior_status
            record.recorded_by = actor
            record.save(update_fields=["status", "asset_status_before", "recorded_by"])
        else:
            record = MaintenanceRecord.objects.create(
                asset=asset,
                maintenance_type=maintenance_type,
                status=MaintenanceRecord.Status.IN_PROGRESS,
                summary=summary,
                description=description,
                scheduled_for=scheduled_for,
                recorded_by=actor,
                asset_status_before=prior_status,
            )
        asset.status = Asset.Status.MAINTENANCE
        asset.save(update_fields=["status", "updated_at"])
        _activity(asset, actor, "maintenance_started", f"Maintenance started: {asset.asset_tag}", {"record_id": record.pk})
    return record


def complete_maintenance(*, record_id, actor, cost=None, notes=""):
    _require_permission(actor, "Assets.manage_maintenance")
    with transaction.atomic():
        record = MaintenanceRecord.objects.select_for_update().select_related("asset").get(pk=record_id)
        if record.status != MaintenanceRecord.Status.IN_PROGRESS:
            raise AssetOperationError("Only in-progress maintenance can be completed.")
        asset = Asset.objects.select_for_update().get(pk=record.asset_id)
        record.status = MaintenanceRecord.Status.COMPLETED
        record.completed_at = timezone.now()
        record.cost = cost
        if notes:
            record.description = f"{record.description}\n\nCompletion notes: {notes}".strip()
        record.full_clean()
        record.save(update_fields=["status", "completed_at", "cost", "description"])
        asset.status = record.asset_status_before or Asset.Status.AVAILABLE
        asset.full_clean()
        asset.save(update_fields=["status", "updated_at"])
        _activity(asset, actor, "maintenance_completed", f"Maintenance completed: {asset.asset_tag}", {"record_id": record.pk})
    return record


def dispose_asset(*, asset_id, actor, disposal_date=None, disposal_value=None, notes=""):
    _require_permission(actor, "Assets.dispose_asset")
    with transaction.atomic():
        asset = Asset.objects.select_for_update().get(pk=asset_id)
        if asset.status in {Asset.Status.DISPOSED, Asset.Status.RETIRED, Asset.Status.MAINTENANCE}:
            raise AssetOperationError("This asset cannot be disposed from its current state.")
        old_location = asset.location
        old_custodian = asset.custodian
        asset.status = Asset.Status.DISPOSED
        asset.custodian = None
        asset.disposal_date = disposal_date or timezone.localdate()
        asset.disposal_value = disposal_value
        asset.full_clean()
        asset.save(update_fields=["status", "custodian", "disposal_date", "disposal_value", "updated_at"])
        AssetMovement.objects.create(
            asset=asset,
            movement_type=AssetMovement.MovementType.DISPOSAL,
            from_location=old_location,
            from_custodian=old_custodian,
            notes=notes,
            performed_by=actor,
        )
        _activity(asset, actor, "asset_disposed", f"Disposed {asset.asset_tag}", {"disposal_value": str(disposal_value) if disposal_value is not None else None})
    return asset


def record_verification(*, asset_id, actor, result=VerificationRecord.Result.VERIFIED, stocktake=None, notes=""):
    _require_permission(actor, "Assets.verify_asset")
    if result == VerificationRecord.Result.PENDING:
        raise AssetOperationError("A verification must record a completed result.")
    with transaction.atomic():
        asset = Asset.objects.select_for_update().get(pk=asset_id)
        record = None
        if stocktake is not None:
            record = VerificationRecord.objects.select_for_update().filter(
                asset=asset,
                stocktake=stocktake,
                result=VerificationRecord.Result.PENDING,
            ).first()
            if record is None:
                raise AssetOperationError("This asset is not awaiting verification in the selected stocktake.")
            record.result = result
            record.notes = notes
            record.verified_by = actor
            record.verified_at = timezone.now()
            record.save(update_fields=["result", "notes", "verified_by", "verified_at"])
        else:
            record = VerificationRecord.objects.create(
                asset=asset,
                result=result,
                notes=notes,
                verified_by=actor,
                verified_at=timezone.now(),
            )
        _activity(asset, actor, "asset_verified", f"Verification recorded for {asset.asset_tag}", {"result": result, "record_id": record.pk})
    return record


def populate_stocktake(*, stocktake, actor):
    _require_permission(actor, "Assets.add_stocktake")
    with transaction.atomic():
        locked_stocktake = Stocktake.objects.select_for_update().get(pk=stocktake.pk)
        if locked_stocktake.status in {Stocktake.Status.COMPLETED, Stocktake.Status.CANCELLED}:
            raise AssetOperationError("A completed or cancelled stocktake cannot be populated.")
        assets = Asset.objects.all()
        if locked_stocktake.location_id:
            assets = assets.filter(location_id=locked_stocktake.location_id)
        asset_rows = list(assets.only("id", "asset_tag"))
        existing_asset_ids = set(
            VerificationRecord.objects.filter(stocktake=locked_stocktake).values_list("asset_id", flat=True)
        )
        new_asset_rows = [asset for asset in asset_rows if asset.pk not in existing_asset_ids]
        VerificationRecord.objects.bulk_create(
            [
                VerificationRecord(asset_id=asset.pk, stocktake=locked_stocktake)
                for asset in new_asset_rows
            ],
            ignore_conflicts=True,
        )
        AssetActivity.objects.bulk_create(
            [
                AssetActivity(
                    asset_id=asset.pk,
                    actor=actor,
                    action="stocktake_started",
                    summary=f"Included {asset.asset_tag} in stocktake {locked_stocktake.name}",
                    details={"stocktake_id": locked_stocktake.pk},
                )
                for asset in new_asset_rows
            ]
        )
    return locked_stocktake
