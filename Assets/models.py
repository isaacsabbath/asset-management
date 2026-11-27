from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class Department(models.Model):
	name = models.CharField(max_length=120, unique=True)
	code = models.CharField(max_length=30, unique=True, blank=True, null=True)
	is_active = models.BooleanField(default=True)

	class Meta:
		ordering = ["name"]

	def __str__(self):
		return self.name


class Location(models.Model):
	name = models.CharField(max_length=150)
	code = models.CharField(max_length=40, unique=True, blank=True, null=True)
	department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="locations")
	address = models.CharField(max_length=255, blank=True)
	is_active = models.BooleanField(default=True)

	class Meta:
		ordering = ["name"]
		constraints = [models.UniqueConstraint(fields=["name", "department"], name="unique_location_per_department")]

	def __str__(self):
		return f"{self.name} ({self.department})" if self.department_id else self.name


class AssetCategory(models.Model):
	name = models.CharField(max_length=100, unique=True)
	slug = models.SlugField(max_length=100, unique=True)
	description = models.TextField(blank=True)
	is_active = models.BooleanField(default=True)
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ["name"]
		verbose_name_plural = "asset categories"

	def __str__(self):
		return self.name


class AssetAttributeDefinition(models.Model):
	class DataType(models.TextChoices):
		TEXT = "text", "Text"
		INTEGER = "integer", "Whole number"
		DECIMAL = "decimal", "Decimal number"
		BOOLEAN = "boolean", "Yes / no"
		DATE = "date", "Date"
		CHOICE = "choice", "Choice"

	category = models.ForeignKey(AssetCategory, on_delete=models.CASCADE, related_name="attribute_definitions")
	name = models.CharField(max_length=100)
	slug = models.SlugField(max_length=100)
	data_type = models.CharField(max_length=20, choices=DataType.choices, default=DataType.TEXT)
	required = models.BooleanField(default=False)
	choices = models.JSONField(default=list, blank=True)
	position = models.PositiveSmallIntegerField(default=0)

	class Meta:
		ordering = ["position", "name"]
		constraints = [models.UniqueConstraint(fields=["category", "slug"], name="unique_category_attribute_slug")]

	def clean(self):
		super().clean()
		if self.data_type == self.DataType.CHOICE and not isinstance(self.choices, list):
			raise ValidationError({"choices": "Choices must be a list of strings."})
		if self.data_type == self.DataType.CHOICE and any(not isinstance(choice, str) for choice in self.choices):
			raise ValidationError({"choices": "Every choice must be a string."})

	def __str__(self):
		return f"{self.category}: {self.name}"


class Asset(models.Model):
	class Status(models.TextChoices):
		AVAILABLE = "available", "Available"
		ALLOCATED = "allocated", "Allocated"
		MAINTENANCE = "maintenance", "Under maintenance"
		RETIRED = "retired", "Retired"
		DISPOSED = "disposed", "Disposed"

	class Condition(models.TextChoices):
		UNKNOWN = "unknown", "Unknown"
		NEW = "new", "New"
		GOOD = "good", "Good"
		FAIR = "fair", "Fair"
		POOR = "poor", "Poor"
		DAMAGED = "damaged", "Damaged"

	asset_tag = models.CharField(max_length=64, unique=True, db_index=True)
	name = models.CharField(max_length=180)
	category = models.ForeignKey(AssetCategory, on_delete=models.PROTECT, related_name="assets")
	manufacturer = models.CharField(max_length=120, blank=True, db_index=True)
	model_number = models.CharField(max_length=120, blank=True)
	serial_number = models.CharField(max_length=150, blank=True, db_index=True)
	department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="assets")
	location = models.ForeignKey(Location, on_delete=models.SET_NULL, null=True, blank=True, related_name="assets")
	purchase_order = models.ForeignKey("PurchaseOrder", on_delete=models.SET_NULL, null=True, blank=True, related_name="acquired_assets")
	custodian = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="custodied_assets")
	status = models.CharField(max_length=20, choices=Status.choices, default=Status.AVAILABLE, db_index=True)
	condition = models.CharField(max_length=20, choices=Condition.choices, default=Condition.UNKNOWN)
	acquisition_date = models.DateField(null=True, blank=True, db_index=True)
	acquisition_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
	current_book_value = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
	warranty_expiry = models.DateField(null=True, blank=True, db_index=True)
	disposal_date = models.DateField(null=True, blank=True)
	disposal_value = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
	notes = models.TextField(blank=True)
	registered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="registered_assets")
	created_at = models.DateTimeField(auto_now_add=True, db_index=True)
	updated_at = models.DateTimeField(auto_now=True)

	class Meta:
		ordering = ["asset_tag"]
		permissions = [
			("allocate_asset", "Can allocate and return assets"),
			("transfer_asset", "Can transfer assets"),
			("dispose_asset", "Can dispose assets"),
			("verify_asset", "Can record asset verification"),
			("view_asset_financials", "Can view asset financial values"),
			("change_asset_financials", "Can change asset financial values"),
			("export_asset", "Can export asset register data"),
		]
		indexes = [
			models.Index(fields=["status", "category"], name="assets_status_category_idx"),
			models.Index(fields=["department", "location"], name="assets_dept_location_idx"),
		]

	def clean(self):
		super().clean()
		if self.status == self.Status.ALLOCATED and not self.custodian_id:
			raise ValidationError({"custodian": "Allocated assets must have a custodian."})
		if self.status in {self.Status.AVAILABLE, self.Status.RETIRED, self.Status.DISPOSED} and self.custodian_id:
			raise ValidationError({"custodian": "Available, retired, and disposed assets cannot have a current custodian."})
		if self.status == self.Status.DISPOSED and not self.disposal_date:
			raise ValidationError({"disposal_date": "Disposed assets require a disposal date."})

	def __str__(self):
		return f"{self.asset_tag} — {self.name}"


class AssetAttributeValue(models.Model):
	asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="attribute_values")
	definition = models.ForeignKey(AssetAttributeDefinition, on_delete=models.PROTECT, related_name="values")
	value = models.JSONField(null=True, blank=True)

	class Meta:
		constraints = [models.UniqueConstraint(fields=["asset", "definition"], name="unique_asset_attribute_value")]

	def clean(self):
		super().clean()
		if self.asset_id and self.definition_id and self.asset.category_id != self.definition.category_id:
			raise ValidationError({"definition": "This attribute does not belong to the asset's category."})
		if self.value is None:
			if self.definition_id and self.definition.required:
				raise ValidationError({"value": "This attribute is required."})
			return

		valid = {
			AssetAttributeDefinition.DataType.TEXT: lambda value: isinstance(value, str),
			AssetAttributeDefinition.DataType.INTEGER: lambda value: isinstance(value, int) and not isinstance(value, bool),
			AssetAttributeDefinition.DataType.DECIMAL: lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
			AssetAttributeDefinition.DataType.BOOLEAN: lambda value: isinstance(value, bool),
			AssetAttributeDefinition.DataType.DATE: lambda value: isinstance(value, str),
			AssetAttributeDefinition.DataType.CHOICE: lambda value: value in self.definition.choices,
		}
		data_type = self.definition.data_type
		if data_type in valid and not valid[data_type](self.value):
			raise ValidationError({"value": f"Value does not match the {self.definition.get_data_type_display()} attribute type."})

	def __str__(self):
		return f"{self.asset.asset_tag}: {self.definition.name}"


class AssetMovement(models.Model):
	class MovementType(models.TextChoices):
		ALLOCATION = "allocation", "Allocation"
		TRANSFER = "transfer", "Transfer"
		RETURN = "return", "Return"
		DISPOSAL = "disposal", "Disposal"
		STATUS_CHANGE = "status_change", "Status change"

	asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="movements")
	movement_type = models.CharField(max_length=20, choices=MovementType.choices)
	from_location = models.ForeignKey(Location, on_delete=models.SET_NULL, null=True, blank=True, related_name="outgoing_asset_movements")
	to_location = models.ForeignKey(Location, on_delete=models.SET_NULL, null=True, blank=True, related_name="incoming_asset_movements")
	from_custodian = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="outgoing_asset_movements")
	to_custodian = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="incoming_asset_movements")
	notes = models.TextField(blank=True)
	performed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="asset_movements_performed")
	occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

	class Meta:
		ordering = ["-occurred_at"]

	def __str__(self):
		return f"{self.get_movement_type_display()} — {self.asset.asset_tag}"


class AssetActivity(models.Model):
	asset = models.ForeignKey(Asset, on_delete=models.SET_NULL, null=True, blank=True, related_name="activities")
	actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="asset_activities")
	action = models.CharField(max_length=80)
	summary = models.CharField(max_length=255)
	details = models.JSONField(default=dict, blank=True)
	occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

	class Meta:
		ordering = ["-occurred_at"]
		verbose_name_plural = "asset activities"

	def __str__(self):
		return f"{self.summary} ({self.occurred_at:%Y-%m-%d %H:%M})"


class MaintenanceRecord(models.Model):
	class Status(models.TextChoices):
		SCHEDULED = "scheduled", "Scheduled"
		IN_PROGRESS = "in_progress", "In progress"
		COMPLETED = "completed", "Completed"
		CANCELLED = "cancelled", "Cancelled"

	class MaintenanceType(models.TextChoices):
		PREVENTIVE = "preventive", "Preventive"
		CORRECTIVE = "corrective", "Corrective"
		WARRANTY = "warranty", "Warranty service"

	asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="maintenance_records")
	maintenance_type = models.CharField(max_length=20, choices=MaintenanceType.choices, default=MaintenanceType.CORRECTIVE)
	status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED, db_index=True)
	summary = models.CharField(max_length=180)
	description = models.TextField(blank=True)
	scheduled_for = models.DateTimeField(null=True, blank=True, db_index=True)
	completed_at = models.DateTimeField(null=True, blank=True)
	asset_status_before = models.CharField(max_length=20, choices=Asset.Status.choices, null=True, blank=True)
	cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
	recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="maintenance_records_created")
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ["-created_at"]
		permissions = [("manage_maintenance", "Can manage asset maintenance")]

	def __str__(self):
		return f"{self.asset.asset_tag}: {self.summary}"


class Stocktake(models.Model):
	class Status(models.TextChoices):
		PLANNED = "planned", "Planned"
		IN_PROGRESS = "in_progress", "In progress"
		COMPLETED = "completed", "Completed"
		CANCELLED = "cancelled", "Cancelled"

	name = models.CharField(max_length=150)
	status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED, db_index=True)
	location = models.ForeignKey(Location, on_delete=models.SET_NULL, null=True, blank=True, related_name="stocktakes")
	starts_at = models.DateTimeField(null=True, blank=True)
	completed_at = models.DateTimeField(null=True, blank=True)
	created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="stocktakes_created")
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ["-created_at"]

	def clean(self):
		super().clean()
		if self.status == self.Status.COMPLETED and self.pk:
			has_pending = self.verification_records.filter(result=VerificationRecord.Result.PENDING).exists()
			if has_pending:
				raise ValidationError({"status": "Resolve pending asset verifications before completing this stocktake."})

	def save(self, *args, **kwargs):
		if self.status == self.Status.COMPLETED and self.completed_at is None:
			self.completed_at = timezone.now()
		super().save(*args, **kwargs)

	def __str__(self):
		return self.name


class VerificationRecord(models.Model):
	class Result(models.TextChoices):
		PENDING = "pending", "Pending"
		VERIFIED = "verified", "Verified"
		MISSING = "missing", "Missing"
		DISCREPANCY = "discrepancy", "Discrepancy"

	stocktake = models.ForeignKey(Stocktake, on_delete=models.CASCADE, related_name="verification_records", null=True, blank=True)
	asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="verification_records")
	result = models.CharField(max_length=20, choices=Result.choices, default=Result.PENDING, db_index=True)
	notes = models.TextField(blank=True)
	verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="asset_verifications")
	verified_at = models.DateTimeField(null=True, blank=True)

	class Meta:
		ordering = ["-verified_at", "asset__asset_tag"]
		constraints = [models.UniqueConstraint(fields=["stocktake", "asset"], name="unique_asset_per_stocktake", condition=models.Q(stocktake__isnull=False))]

	def __str__(self):
		return f"{self.asset.asset_tag}: {self.get_result_display()}"


class Supplier(models.Model):
	name = models.CharField(max_length=180, unique=True)
	contact_name = models.CharField(max_length=120, blank=True)
	email = models.EmailField(blank=True)
	phone = models.CharField(max_length=50, blank=True)
	is_active = models.BooleanField(default=True)

	class Meta:
		ordering = ["name"]

	def __str__(self):
		return self.name


class ProcurementRequest(models.Model):
	class Status(models.TextChoices):
		DRAFT = "draft", "Draft"
		SUBMITTED = "submitted", "Submitted"
		APPROVED = "approved", "Approved"
		REJECTED = "rejected", "Rejected"
		ORDERED = "ordered", "Ordered"
		RECEIVED = "received", "Received"
		CANCELLED = "cancelled", "Cancelled"

	reference = models.CharField(max_length=50, unique=True)
	title = models.CharField(max_length=180)
	description = models.TextField(blank=True)
	department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="procurement_requests")
	status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
	requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="procurement_requests")
	required_by = models.DateField(null=True, blank=True)
	estimated_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
	created_at = models.DateTimeField(auto_now_add=True, db_index=True)

	class Meta:
		ordering = ["-created_at"]
		permissions = [("approve_procurementrequest", "Can approve procurement requests")]

	def __str__(self):
		return f"{self.reference}: {self.title}"


class PurchaseOrder(models.Model):
	class Status(models.TextChoices):
		DRAFT = "draft", "Draft"
		PLACED = "placed", "Placed"
		PARTIALLY_RECEIVED = "partially_received", "Partially received"
		RECEIVED = "received", "Received"
		CANCELLED = "cancelled", "Cancelled"

	reference = models.CharField(max_length=60, unique=True)
	request = models.ForeignKey(ProcurementRequest, on_delete=models.SET_NULL, null=True, blank=True, related_name="purchase_orders")
	supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="purchase_orders")
	status = models.CharField(max_length=24, choices=Status.choices, default=Status.DRAFT, db_index=True)
	ordered_at = models.DateField(null=True, blank=True)
	expected_delivery = models.DateField(null=True, blank=True, db_index=True)
	total_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
	created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="purchase_orders_created")
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ["-created_at"]

	def __str__(self):
		return self.reference


class GoodsReceipt(models.Model):
	purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="receipts")
	reference = models.CharField(max_length=60, unique=True)
	received_at = models.DateTimeField(default=timezone.now, db_index=True)
	received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="goods_receipts")
	notes = models.TextField(blank=True)

	class Meta:
		ordering = ["-received_at"]

	def __str__(self):
		return self.reference


class DepreciationRecord(models.Model):
	asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="depreciation_records")
	period_end = models.DateField(db_index=True)
	depreciation_amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(0)])
	book_value_after = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(0)])
	recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="depreciation_records_created")

	class Meta:
		ordering = ["-period_end"]
		constraints = [models.UniqueConstraint(fields=["asset", "period_end"], name="unique_asset_depreciation_period")]

	def __str__(self):
		return f"{self.asset.asset_tag}: {self.period_end}"
