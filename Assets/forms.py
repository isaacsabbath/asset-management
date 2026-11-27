from django import forms
from django.contrib.auth import get_user_model

from .models import Asset, Department, Location, MaintenanceRecord, Stocktake, VerificationRecord


class AssetOperationsForm(forms.Form):
    OPERATION_PERMISSIONS = {
        "allocate": "Assets.allocate_asset",
        "return": "Assets.allocate_asset",
        "transfer": "Assets.transfer_asset",
        "maintenance": "Assets.manage_maintenance",
        "complete_maintenance": "Assets.manage_maintenance",
        "dispose": "Assets.dispose_asset",
        "verify": "Assets.verify_asset",
    }

    operation = forms.ChoiceField(label="Operation")
    custodian = forms.ModelChoiceField(queryset=get_user_model().objects.filter(is_active=True), required=False)
    location = forms.ModelChoiceField(queryset=Location.objects.filter(is_active=True), required=False)
    department = forms.ModelChoiceField(queryset=Department.objects.filter(is_active=True), required=False)
    summary = forms.CharField(max_length=180, required=False)
    maintenance_record = forms.ModelChoiceField(queryset=MaintenanceRecord.objects.none(), required=False)
    scheduled_record = forms.ModelChoiceField(queryset=MaintenanceRecord.objects.none(), required=False)
    stocktake = forms.ModelChoiceField(queryset=Stocktake.objects.none(), required=False)
    maintenance_type = forms.ChoiceField(choices=MaintenanceRecord.MaintenanceType.choices, required=False)
    maintenance_cost = forms.DecimalField(required=False, min_value=0, max_digits=12, decimal_places=2)
    verification_result = forms.ChoiceField(
        choices=[choice for choice in VerificationRecord.Result.choices if choice[0] != VerificationRecord.Result.PENDING],
        required=False,
    )
    disposal_date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    disposal_value = forms.DecimalField(required=False, min_value=0, max_digits=14, decimal_places=2)
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, user, asset=None, **kwargs):
        super().__init__(*args, **kwargs)
        allowed = [
            (operation, label)
            for operation, label in (
                ("allocate", "Allocate to a custodian"),
                ("return", "Record a return"),
                ("transfer", "Transfer location or custodian"),
                ("maintenance", "Start maintenance"),
                ("complete_maintenance", "Complete in-progress maintenance"),
                ("dispose", "Dispose asset"),
                ("verify", "Record verification"),
            )
            if user.has_perm(self.OPERATION_PERMISSIONS[operation])
        ]
        self.fields["operation"].choices = allowed
        self.fields["custodian"].queryset = get_user_model().objects.filter(is_active=True).order_by("username")
        self.fields["location"].queryset = Location.objects.filter(is_active=True).order_by("name")
        self.fields["department"].queryset = Department.objects.filter(is_active=True).order_by("name")
        if not user.has_perm("Assets.view_asset_financials"):
            self.fields.pop("maintenance_cost")
            self.fields.pop("disposal_value")
        if asset is not None:
            self.fields["maintenance_record"].queryset = asset.maintenance_records.filter(
                status=MaintenanceRecord.Status.IN_PROGRESS
            ).order_by("-created_at")
            self.fields["scheduled_record"].queryset = asset.maintenance_records.filter(
                status=MaintenanceRecord.Status.SCHEDULED
            ).order_by("scheduled_for", "-created_at")
            self.fields["stocktake"].queryset = asset.verification_records.filter(
                result=VerificationRecord.Result.PENDING,
                stocktake__status__in=[Stocktake.Status.PLANNED, Stocktake.Status.IN_PROGRESS],
            ).select_related("stocktake").values_list("stocktake", flat=True).distinct()
            self.fields["stocktake"].queryset = Stocktake.objects.filter(
                pk__in=self.fields["stocktake"].queryset
            ).order_by("-created_at")

    def clean(self):
        cleaned = super().clean()
        operation = cleaned.get("operation")
        if operation == "allocate" and not cleaned.get("custodian"):
            self.add_error("custodian", "Choose a custodian for this allocation.")
        elif operation == "transfer" and not any((cleaned.get("location"), cleaned.get("department"), cleaned.get("custodian"))):
            self.add_error("location", "Choose at least one destination field for a transfer.")
        elif operation == "maintenance" and not cleaned.get("summary") and not cleaned.get("scheduled_record"):
            self.add_error("summary", "Enter a maintenance summary.")
        elif operation == "complete_maintenance" and not cleaned.get("maintenance_record"):
            self.add_error("maintenance_record", "Choose an in-progress maintenance record.")
        elif operation == "verify" and not cleaned.get("verification_result"):
            self.add_error("verification_result", "Choose a verification result.")
        return cleaned
