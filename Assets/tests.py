from django.core.exceptions import PermissionDenied, ValidationError
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from Users.models import User

from .models import (
	Asset,
	AssetAttributeDefinition,
	AssetAttributeValue,
	AssetCategory,
	AssetMovement,
	Department,
	Location,
	Stocktake,
	VerificationRecord,
)
from .services.assets import (
	allocate_asset,
	complete_maintenance,
	dispose_asset,
	populate_stocktake,
	record_verification,
	return_asset,
	start_maintenance,
	transfer_asset,
)


class AssetLifecycleServiceTests(TestCase):
	def setUp(self):
		self.admin = User.objects.create_superuser(
			email="asset-admin@example.com",
			username="Asset Admin",
			department="Operations",
			password="Good-admin-password-935!",
		)
		self.custodian = User.objects.create_user(
			email="custodian@example.com",
			username="Custodian",
			department="Operations",
			password="Good-custodian-password-935!",
		)
		self.next_custodian = User.objects.create_user(
			email="next@example.com",
			username="Next Custodian",
			department="Finance",
			password="Good-next-password-935!",
		)
		self.department = Department.objects.create(name="Operations", code="OPS")
		self.office = Location.objects.create(name="Main office", code="HQ", department=self.department)
		self.store = Location.objects.create(name="Equipment store", code="STORE", department=self.department)
		self.category = AssetCategory.objects.create(name="Laptop", slug="laptop")
		self.asset = Asset.objects.create(
			asset_tag="EAM-001",
			name="Test laptop",
			category=self.category,
			department=self.department,
			location=self.office,
		)

	def test_allocate_return_and_transfer_retain_movement_history(self):
		allocate_asset(asset_id=self.asset.pk, custodian=self.custodian, actor=self.admin)
		self.asset.refresh_from_db()
		self.assertEqual(self.asset.status, Asset.Status.ALLOCATED)
		self.assertEqual(self.asset.custodian, self.custodian)

		transfer_asset(
			asset_id=self.asset.pk,
			actor=self.admin,
			new_location=self.store,
			new_custodian=self.next_custodian,
		)
		self.asset.refresh_from_db()
		self.assertEqual(self.asset.location, self.store)
		self.assertEqual(self.asset.custodian, self.next_custodian)

		return_asset(asset_id=self.asset.pk, actor=self.admin)
		self.asset.refresh_from_db()
		self.assertEqual(self.asset.status, Asset.Status.AVAILABLE)
		self.assertIsNone(self.asset.custodian)

		movements = list(self.asset.movements.order_by("occurred_at"))
		self.assertEqual(
			[movement.movement_type for movement in movements],
			[AssetMovement.MovementType.ALLOCATION, AssetMovement.MovementType.TRANSFER, AssetMovement.MovementType.RETURN],
		)
		self.assertEqual(movements[1].from_custodian, self.custodian)
		self.assertEqual(movements[1].to_custodian, self.next_custodian)

	def test_allocation_requires_available_state_and_records_history(self):
		record = start_maintenance(asset_id=self.asset.pk, summary="Screen repair", actor=self.admin)

		with self.assertRaises(ValidationError):
			allocate_asset(asset_id=self.asset.pk, custodian=self.custodian, actor=self.admin)

		complete_maintenance(record_id=record.pk, actor=self.admin)
		allocate_asset(asset_id=self.asset.pk, custodian=self.custodian, actor=self.admin)
		self.asset.refresh_from_db()
		self.assertEqual(self.asset.status, Asset.Status.ALLOCATED)

	def test_maintenance_restores_previous_allocation_state(self):
		allocate_asset(asset_id=self.asset.pk, custodian=self.custodian, actor=self.admin)
		record = start_maintenance(asset_id=self.asset.pk, summary="Repair", actor=self.admin)
		self.asset.refresh_from_db()
		self.assertEqual(self.asset.status, Asset.Status.MAINTENANCE)

		complete_maintenance(record_id=record.pk, actor=self.admin, cost="25.50")
		self.asset.refresh_from_db()
		self.assertEqual(self.asset.status, Asset.Status.ALLOCATED)
		self.assertEqual(self.asset.custodian, self.custodian)

	def test_disposal_is_terminal_and_cannot_be_allocated(self):
		dispose_asset(asset_id=self.asset.pk, actor=self.admin, disposal_value="10.00")
		self.asset.refresh_from_db()
		self.assertEqual(self.asset.status, Asset.Status.DISPOSED)

		with self.assertRaises(ValidationError):
			allocate_asset(asset_id=self.asset.pk, custodian=self.custodian, actor=self.admin)

	def test_operation_requires_django_permission(self):
		with self.assertRaises(PermissionDenied):
			allocate_asset(asset_id=self.asset.pk, custodian=self.custodian, actor=self.custodian)

	def test_category_attributes_validate_type_and_category(self):
		definition = AssetAttributeDefinition.objects.create(
			category=self.category,
			name="RAM (GB)",
			slug="ram-gb",
			data_type=AssetAttributeDefinition.DataType.INTEGER,
			required=True,
		)
		valid_value = AssetAttributeValue(asset=self.asset, definition=definition, value=16)
		valid_value.full_clean()

		invalid_value = AssetAttributeValue(asset=self.asset, definition=definition, value="sixteen")
		with self.assertRaises(ValidationError):
			invalid_value.full_clean()

	def test_stocktake_populates_pending_items_and_records_verification(self):
		stocktake = Stocktake.objects.create(
			name="Quarterly verification",
			status=Stocktake.Status.IN_PROGRESS,
			location=self.office,
			created_by=self.admin,
		)
		populate_stocktake(stocktake=stocktake, actor=self.admin)

		pending = self.asset.verification_records.get(stocktake=stocktake)
		self.assertEqual(pending.result, VerificationRecord.Result.PENDING)

		record_verification(
			asset_id=self.asset.pk,
			actor=self.admin,
			stocktake=stocktake,
			result=VerificationRecord.Result.VERIFIED,
			notes="Present and serial verified",
		)
		pending.refresh_from_db()
		self.assertEqual(pending.result, VerificationRecord.Result.VERIFIED)
		self.assertIsNotNone(pending.verified_at)

		stocktake.status = Stocktake.Status.COMPLETED
		stocktake.full_clean()
		stocktake.save()
		self.assertIsNotNone(stocktake.completed_at)


class AssetAdminTests(TestCase):
	def setUp(self):
		self.admin = User.objects.create_superuser(
			email="dashboard-admin@example.com",
			username="Dashboard Admin",
			department="Administration",
			password="Strong-dashboard-password-935!",
		)
		self.category = AssetCategory.objects.create(name="Monitor", slug="monitor")
		self.asset = Asset.objects.create(
			asset_tag="MON-001",
			name="Desk monitor",
			category=self.category,
			manufacturer="Example Corp",
			acquisition_cost="350.00",
		)
		self.client.force_login(self.admin)

	def test_admin_inventory_is_searchable_and_state_fields_are_read_only(self):
		url = reverse("admin:Assets_asset_changelist")
		response = self.client.get(url, {"q": "MON-001"})

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, "MON-001")
		self.assertContains(response, "Operations")
		self.assertFalse(response.context["cl"].model_admin.has_delete_permission(response.wsgi_request))

		change_response = self.client.get(reverse("admin:Assets_asset_change", args=[self.asset.pk]))
		self.assertEqual(change_response.status_code, 200)
		self.assertNotContains(change_response, 'name="status"')

	def test_admin_dashboard_aggregates_real_asset_data(self):
		response = self.client.get(reverse("admin:index"))

		self.assertEqual(response.status_code, 200)
		metrics = response.context["eam_asset_dashboard"]
		self.assertEqual(metrics["total"], 1)
		self.assertEqual(metrics["available"], 1)
		self.assertEqual(metrics["acquisition_value"], 350)
		self.assertContains(response, "Assets by category")
		self.assertContains(response, "Monitor")

	def test_admin_operations_route_executes_and_audits_allocation(self):
		custodian = User.objects.create_user(
			email="new-custodian@example.com",
			username="New Custodian",
			department="Operations",
			password="Good-custodian-password-936!",
		)
		operation_url = reverse("admin:assets_asset_operations", args=[self.asset.pk])
		self.assertEqual(self.client.get(operation_url).status_code, 200)

		response = self.client.post(operation_url, {
			"operation": "allocate",
			"custodian": custodian.pk,
			"notes": "Issued to department staff",
		})

		self.assertEqual(response.status_code, 302)
		self.asset.refresh_from_db()
		self.assertEqual(self.asset.status, Asset.Status.ALLOCATED)
		self.assertEqual(self.asset.custodian, custodian)
		self.assertEqual(self.asset.movements.get().movement_type, AssetMovement.MovementType.ALLOCATION)

	def test_asset_view_permission_does_not_expose_financial_values(self):
		limited_user = User.objects.create_user(
			email="asset-viewer@example.com",
			username="Asset Viewer",
			department="Operations",
			password="Good-viewer-password-935!",
			is_staff=True,
		)
		view_asset_permission = Permission.objects.get(
			codename="view_asset",
			content_type__app_label="Assets",
		)
		limited_user.user_permissions.add(view_asset_permission)
		self.client.force_login(limited_user)

		response = self.client.get(reverse("admin:Assets_asset_change", args=[self.asset.pk]))
		self.assertEqual(response.status_code, 200)
		self.assertNotContains(response, "acquisition_cost")
		self.assertNotContains(response, "current_book_value")

		dashboard = self.client.get(reverse("admin:index"))
		self.assertIsNone(dashboard.context["eam_asset_dashboard"]["acquisition_value"])

	def test_asset_export_requires_permission_and_excludes_financial_data(self):
		limited_user = User.objects.create_user(
			email="asset-exporter@example.com",
			username="Asset Exporter",
			department="Operations",
			password="Good-exporter-password-935!",
			is_staff=True,
		)
		limited_user.user_permissions.add(
			Permission.objects.get(codename="view_asset", content_type__app_label="Assets"),
			Permission.objects.get(codename="export_asset", content_type__app_label="Assets"),
		)
		self.client.force_login(limited_user)

		response = self.client.post(reverse("admin:Assets_asset_changelist"), {
			"action": "export_assets_csv",
			"_selected_action": [str(self.asset.pk)],
		})

		self.assertEqual(response.status_code, 200)
		self.assertIn("text/csv", response["Content-Type"])
		self.assertIn("MON-001", response.content.decode())
		self.assertNotIn("350.00", response.content.decode())
