import csv
from datetime import timedelta

from django.contrib import admin
from django.contrib.admin import SimpleListFilter
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.html import format_html, format_html_join
from django.urls import path, reverse
from django.utils import timezone

from .models import (
	Asset,
	AssetActivity,
	AssetAttributeDefinition,
	AssetAttributeValue,
	AssetCategory,
	AssetMovement,
	Department,
	DepreciationRecord,
	GoodsReceipt,
	Location,
	MaintenanceRecord,
	ProcurementRequest,
	PurchaseOrder,
	Stocktake,
	Supplier,
	VerificationRecord,
)
from core.admin_tabs import TabbedChangeFormMixin
from .forms import AssetOperationsForm
from .services.assets import (
	allocate_asset,
	complete_maintenance,
	dispose_asset,
	record_verification,
	register_asset,
	return_asset,
	start_maintenance,
	populate_stocktake,
	transfer_asset,
)


class WarrantyFilter(SimpleListFilter):
	title = "warranty"
	parameter_name = "warranty"

	def lookups(self, request, model_admin):
		return (("expired", "Expired"), ("expiring", "Expiring in 30 days"))

	def queryset(self, request, queryset):
		today = timezone.localdate()
		if self.value() == "expired":
			return queryset.filter(warranty_expiry__lt=today)
		if self.value() == "expiring":
			return queryset.filter(warranty_expiry__gte=today, warranty_expiry__lte=today + timedelta(days=30))
		return queryset


class MaintenanceTimingFilter(SimpleListFilter):
	title = "schedule timing"
	parameter_name = "timing"

	def lookups(self, request, model_admin):
		return (("overdue", "Overdue"), ("upcoming", "Upcoming (30 days)"))

	def queryset(self, request, queryset):
		now = timezone.now()
		if self.value() == "overdue":
			return queryset.filter(status=MaintenanceRecord.Status.SCHEDULED, scheduled_for__lt=now)
		if self.value() == "upcoming":
			return queryset.filter(status=MaintenanceRecord.Status.SCHEDULED, scheduled_for__gte=now, scheduled_for__lte=now + timedelta(days=30))
		return queryset


class DeliveryTimingFilter(SimpleListFilter):
	title = "delivery timing"
	parameter_name = "delivery"

	def lookups(self, request, model_admin):
		return (("delayed", "Delayed"),)

	def queryset(self, request, queryset):
		if self.value() == "delayed":
			return queryset.filter(
				status__in=[PurchaseOrder.Status.PLACED, PurchaseOrder.Status.PARTIALLY_RECEIVED],
				expected_delivery__lt=timezone.localdate(),
			)
		return queryset


class AssetAttributeDefinitionInline(admin.TabularInline):
	model = AssetAttributeDefinition
	extra = 0
	prepopulated_fields = {"slug": ("name",)}


class AssetAttributeValueInline(admin.TabularInline):
	model = AssetAttributeValue
	extra = 0
	autocomplete_fields = ("definition",)


@admin.register(Asset)
class AssetAdmin(TabbedChangeFormMixin, admin.ModelAdmin):
	list_display = (
		"asset_tag", "name", "category", "manufacturer", "model_number",
		"location", "department", "custodian", "status", "condition", "warranty_expiry", "operations_link",
	)
	list_filter = ("status", "condition", "category", "department", "location", WarrantyFilter)
	search_fields = ("asset_tag", "name", "serial_number", "manufacturer", "model_number", "custodian__email")
	list_select_related = ("category", "department", "location", "custodian", "purchase_order")
	list_per_page = 50
	actions = ("export_assets_csv",)

	def has_delete_permission(self, request, obj=None):
		return False
	date_hierarchy = "created_at"
	inlines = (AssetAttributeValueInline,)
	autocomplete_fields = ("category", "department", "location", "custodian", "purchase_order")
	fieldsets = (
		("General information", {"fields": ("asset_tag", "name", "category")}),
		("Technical specifications", {"fields": ("manufacturer", "model_number", "serial_number")}),
		("Allocation and lifecycle", {"fields": ("status", "condition", "department", "location", "custodian", "movement_history_display")}),
		("Procurement and acquisition", {"fields": ("purchase_order", "acquisition_date", "acquisition_cost", "current_book_value", "warranty_expiry")}),
		("Maintenance history", {"fields": ("maintenance_history_display",)}),
		("Verification history", {"fields": ("verification_history_display",)}),
		("Disposal", {"fields": ("disposal_date", "disposal_value")}),
		("Audit trail and notes", {"fields": ("activity_history_display", "notes", "registered_by", "created_at", "updated_at")}),
	)
	readonly_fields = (
		"registered_by", "created_at", "updated_at", "status", "custodian",
		"disposal_date", "disposal_value", "movement_history_display",
		"maintenance_history_display", "verification_history_display", "activity_history_display",
	)

	def get_tab_counts(self, request, obj):
		"""Badge numbers for the record tabs (shown on the asset change form)."""
		return {
			"Allocation and lifecycle": obj.movements.count(),
			"Maintenance history": obj.maintenance_records.count(),
			"Verification history": obj.verification_records.count(),
			"Audit trail and notes": obj.activities.count(),
		}

	def get_fieldsets(self, request, obj=None):
		fieldsets = super().get_fieldsets(request, obj)
		if request.user.has_perm("Assets.view_asset_financials"):
			return fieldsets
		sensitive_fields = {"acquisition_cost", "current_book_value", "disposal_value"}
		return tuple(
			(name, {**options, "fields": tuple(field for field in options["fields"] if field not in sensitive_fields)})
			for name, options in fieldsets
			if any(field not in sensitive_fields for field in options["fields"])
		)

	def get_readonly_fields(self, request, obj=None):
		fields = list(super().get_readonly_fields(request, obj))
		if not request.user.has_perm("Assets.change_asset_financials"):
			fields.extend(("acquisition_cost", "current_book_value", "disposal_value"))
		return tuple(fields)

	@admin.action(description="Export selected assets as CSV", permissions=["export_asset"])
	def export_assets_csv(self, request, queryset):
		response = HttpResponse(content_type="text/csv; charset=utf-8")
		response["Content-Disposition"] = 'attachment; filename="eam-assets.csv"'
		writer = csv.writer(response)
		writer.writerow((
			"Asset tag", "Name", "Category", "Manufacturer", "Model", "Serial number",
			"Location", "Department", "Custodian", "Status", "Condition", "Acquisition date", "Warranty expiry",
		))
		for asset in queryset.select_related("category", "location", "department", "custodian").iterator():
			writer.writerow((
				asset.asset_tag, asset.name, asset.category.name, asset.manufacturer, asset.model_number,
				asset.serial_number, asset.location.name if asset.location else "",
				asset.department.name if asset.department else "",
				asset.custodian.email if asset.custodian else "", asset.get_status_display(),
				asset.get_condition_display(), asset.acquisition_date or "", asset.warranty_expiry or "",
			))
		return response

	def has_export_asset_permission(self, request):
		return request.user.has_perm("Assets.export_asset")

	def get_urls(self):
		custom_urls = [
			path(
				"<path:object_id>/operations/",
				self.admin_site.admin_view(self.operations_view),
				name="assets_asset_operations",
			),
		]
		return custom_urls + super().get_urls()

	@admin.display(description="Operations")
	def operations_link(self, obj):
		url = reverse("admin:assets_asset_operations", args=[obj.pk])
		return format_html('<a href="{}">Operations</a>', url)

	@admin.display(description="Recent movement history")
	def movement_history_display(self, obj):
		rows = obj.movements.select_related("performed_by").order_by("-occurred_at")[:8]
		if not rows:
			return "No movement history recorded."
		return format_html_join(
			"",
			"<div>{} · {} · {}</div>",
			((row.get_movement_type_display(), row.occurred_at, row.performed_by or "System") for row in rows),
		)

	@admin.display(description="Maintenance history")
	def maintenance_history_display(self, obj):
		rows = obj.maintenance_records.order_by("-created_at")[:8]
		if not rows:
			return "No maintenance records."
		return format_html_join(
			"",
			"<div><a href='{}'>{}</a> · {} · {}</div>",
			((reverse("admin:Assets_maintenancerecord_change", args=[row.pk]), row.summary, row.get_status_display(), row.created_at) for row in rows),
		)

	@admin.display(description="Verification history")
	def verification_history_display(self, obj):
		rows = obj.verification_records.select_related("verified_by").order_by("-verified_at")[:8]
		if not rows:
			return "No verification records."
		return format_html_join(
			"",
			"<div>{} · {} · {}</div>",
			((row.get_result_display(), row.verified_at or "Pending", row.verified_by or "Unassigned") for row in rows),
		)

	@admin.display(description="Recent audit activity")
	def activity_history_display(self, obj):
		rows = obj.activities.select_related("actor").order_by("-occurred_at")[:8]
		if not rows:
			return "No activity events recorded."
		return format_html_join(
			"",
			"<div>{} · {} · {}</div>",
			((row.summary, row.actor or "System", row.occurred_at) for row in rows),
		)

	def operations_view(self, request, object_id):
		asset = get_object_or_404(Asset, pk=object_id)
		if not self.has_view_or_change_permission(request, asset):
			raise PermissionDenied

		form = AssetOperationsForm(request.POST or None, user=request.user, asset=asset)
		if request.method == "POST" and form.is_valid():
			data = form.cleaned_data
			try:
				operation = data["operation"]
				if operation == "allocate":
					allocate_asset(asset_id=asset.pk, custodian=data["custodian"], actor=request.user, notes=data["notes"])
					success_message = "Asset allocated."
				elif operation == "return":
					return_asset(asset_id=asset.pk, actor=request.user, notes=data["notes"])
					success_message = "Asset return recorded."
				elif operation == "transfer":
					transfer_asset(
						asset_id=asset.pk,
						actor=request.user,
						new_location=data["location"],
						new_custodian=data["custodian"],
						department=data["department"],
						notes=data["notes"],
					)
					success_message = "Asset transfer recorded."
				elif operation == "maintenance":
					start_maintenance(
						asset_id=asset.pk,
						summary=data["summary"] or (data["scheduled_record"].summary if data["scheduled_record"] else "Maintenance"),
						maintenance_type=data["maintenance_type"] or MaintenanceRecord.MaintenanceType.CORRECTIVE,
						actor=request.user,
						description=data["notes"],
						record_id=data["scheduled_record"].pk if data["scheduled_record"] else None,
					)
					success_message = "Maintenance started."
				elif operation == "complete_maintenance":
					complete_maintenance(
						record_id=data["maintenance_record"].pk,
						actor=request.user,
						cost=data.get("maintenance_cost"),
						notes=data["notes"],
					)
					success_message = "Maintenance completed and previous asset state restored."
				elif operation == "dispose":
					dispose_asset(
						asset_id=asset.pk,
						actor=request.user,
						disposal_date=data["disposal_date"],
						disposal_value=data.get("disposal_value"),
						notes=data["notes"],
					)
					success_message = "Asset disposal recorded."
				elif operation == "verify":
					record_verification(
						asset_id=asset.pk,
						actor=request.user,
						result=data["verification_result"],
							stocktake=data["stocktake"],
						notes=data["notes"],
					)
					success_message = "Asset verification recorded."
				else:
					raise ValidationError("Select a valid asset operation.")
			except ValidationError as error:
				form.add_error(None, error)
			else:
				self.message_user(request, success_message, level=messages.SUCCESS)
				return redirect("admin:Assets_asset_changelist")

		context = {
			**self.admin_site.each_context(request),
			"title": f"Manage {asset.asset_tag}",
			"asset": asset,
			"form": form,
			"opts": self.model._meta,
			"has_view_permission": True,
			"original": asset,
		}
		return render(request, "admin/assets/operations.html", context)

@admin.register(AssetCategory)
class AssetCategoryAdmin(admin.ModelAdmin):
	list_display = ("name", "slug", "is_active", "created_at")
	list_filter = ("is_active",)
	search_fields = ("name", "slug", "description")
	prepopulated_fields = {"slug": ("name",)}
	inlines = (AssetAttributeDefinitionInline,)


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
	list_display = ("name", "code", "is_active")
	list_filter = ("is_active",)
	search_fields = ("name", "code")


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
	list_display = ("name", "code", "department", "is_active")
	list_filter = ("is_active", "department")
	search_fields = ("name", "code", "address", "department__name")
	list_select_related = ("department",)
	autocomplete_fields = ("department",)


@admin.register(AssetAttributeDefinition)
class AssetAttributeDefinitionAdmin(admin.ModelAdmin):
	list_display = ("name", "category", "data_type", "required", "position")
	list_filter = ("category", "data_type", "required")
	search_fields = ("name", "slug", "category__name")
	autocomplete_fields = ("category",)
	prepopulated_fields = {"slug": ("name",)}


@admin.register(MaintenanceRecord)
class MaintenanceRecordAdmin(admin.ModelAdmin):
	list_display = ("asset", "summary", "maintenance_type", "status", "scheduled_for", "completed_at", "cost")
	list_filter = ("status", "maintenance_type", MaintenanceTimingFilter)
	search_fields = ("asset__asset_tag", "asset__name", "summary", "description")
	list_select_related = ("asset", "recorded_by")
	list_per_page = 50
	autocomplete_fields = ("asset", "recorded_by")
	readonly_fields = ("status", "asset_status_before", "completed_at", "recorded_by", "created_at")

	def save_model(self, request, obj, form, change):
		if not change:
			obj.recorded_by = request.user
		super().save_model(request, obj, form, change)


@admin.register(Stocktake)
class StocktakeAdmin(admin.ModelAdmin):
	list_display = ("name", "status", "location", "starts_at", "completed_at", "created_by")
	list_filter = ("status", "location")
	search_fields = ("name",)
	list_select_related = ("location", "created_by")
	autocomplete_fields = ("location", "created_by")
	readonly_fields = ("created_at",)

	def save_model(self, request, obj, form, change):
		if not change:
			obj.created_by = request.user
			obj.status = Stocktake.Status.IN_PROGRESS
			obj.starts_at = obj.starts_at or timezone.now()
		super().save_model(request, obj, form, change)
		if not change:
			populate_stocktake(stocktake=obj, actor=request.user)


@admin.register(VerificationRecord)
class VerificationRecordAdmin(admin.ModelAdmin):
	list_display = ("asset", "stocktake", "result", "verified_by", "verified_at")
	list_filter = ("result", "verified_at")
	search_fields = ("asset__asset_tag", "asset__name", "notes")
	list_select_related = ("asset", "stocktake", "verified_by")
	list_per_page = 50
	autocomplete_fields = ("asset", "stocktake", "verified_by")
	readonly_fields = tuple(field.name for field in VerificationRecord._meta.fields)

	def has_add_permission(self, request):
		return False

	def has_change_permission(self, request, obj=None):
		return request.user.has_perm("Assets.view_verificationrecord")

	def has_delete_permission(self, request, obj=None):
		return False


@admin.register(AssetMovement)
class AssetMovementAdmin(admin.ModelAdmin):
	list_display = ("asset", "movement_type", "from_location", "to_location", "from_custodian", "to_custodian", "performed_by", "occurred_at")
	list_filter = ("movement_type", "occurred_at")
	search_fields = ("asset__asset_tag", "asset__name", "notes")
	list_select_related = ("asset", "from_location", "to_location", "from_custodian", "to_custodian", "performed_by")
	readonly_fields = tuple(field.name for field in AssetMovement._meta.fields)
	list_per_page = 50

	def has_add_permission(self, request):
		return False

	def has_change_permission(self, request, obj=None):
		return request.user.has_perm("Assets.view_assetmovement")

	def has_delete_permission(self, request, obj=None):
		return False


@admin.register(AssetActivity)
class AssetActivityAdmin(admin.ModelAdmin):
	list_display = ("occurred_at", "actor", "action", "asset", "summary")
	list_filter = ("action", "occurred_at")
	search_fields = ("summary", "action", "asset__asset_tag", "actor__email")
	list_select_related = ("asset", "actor")
	readonly_fields = tuple(field.name for field in AssetActivity._meta.fields)
	list_per_page = 50

	def has_add_permission(self, request):
		return False

	def has_change_permission(self, request, obj=None):
		return request.user.has_perm("Assets.view_assetactivity")

	def has_delete_permission(self, request, obj=None):
		return False


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
	list_display = ("name", "contact_name", "email", "phone", "is_active")
	list_filter = ("is_active",)
	search_fields = ("name", "contact_name", "email", "phone")


@admin.register(ProcurementRequest)
class ProcurementRequestAdmin(admin.ModelAdmin):
	list_display = ("reference", "title", "department", "status", "requested_by", "required_by", "estimated_cost", "created_at")
	list_filter = ("status", "department", "created_at")
	search_fields = ("reference", "title", "description", "requested_by__email")
	list_select_related = ("department", "requested_by")
	autocomplete_fields = ("department", "requested_by")
	readonly_fields = ("created_at",)
	list_per_page = 50


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(admin.ModelAdmin):
	list_display = ("reference", "supplier", "request", "status", "ordered_at", "expected_delivery", "total_cost")
	list_filter = ("status", "expected_delivery", "supplier", DeliveryTimingFilter)
	search_fields = ("reference", "supplier__name", "request__reference")
	list_select_related = ("supplier", "request", "created_by")
	autocomplete_fields = ("request", "supplier", "created_by")
	readonly_fields = ("created_at",)
	list_per_page = 50


@admin.register(GoodsReceipt)
class GoodsReceiptAdmin(admin.ModelAdmin):
	list_display = ("reference", "purchase_order", "received_at", "received_by")
	list_filter = ("received_at",)
	search_fields = ("reference", "purchase_order__reference", "notes")
	list_select_related = ("purchase_order", "received_by")
	autocomplete_fields = ("purchase_order", "received_by")


@admin.register(DepreciationRecord)
class DepreciationRecordAdmin(admin.ModelAdmin):
	list_display = ("asset", "period_end", "depreciation_amount", "book_value_after", "recorded_by")
	list_filter = ("period_end",)
	search_fields = ("asset__asset_tag", "asset__name")
	list_select_related = ("asset", "recorded_by")
	autocomplete_fields = ("asset", "recorded_by")
	list_per_page = 50

	def has_view_permission(self, request, obj=None):
		return (
			request.user.has_perm("Assets.view_asset_financials")
			and super().has_view_permission(request, obj)
		)

	def has_add_permission(self, request):
		return (
			request.user.has_perm("Assets.change_asset_financials")
			and super().has_add_permission(request)
		)

	def has_change_permission(self, request, obj=None):
		return (
			request.user.has_perm("Assets.change_asset_financials")
			and super().has_change_permission(request, obj)
		)

	def has_delete_permission(self, request, obj=None):
		return (
			request.user.has_perm("Assets.change_asset_financials")
			and super().has_delete_permission(request, obj)
		)
