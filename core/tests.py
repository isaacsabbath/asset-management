from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from Users.models import Role, UserRole
from Users.services import seed_system_roles
from assets.models import Asset, AssetStatusHistory
from assets.services import register_asset, transition_asset, validate_attributes
from catalog.models import Category, FieldDefinition
from core.models import AuditLog, NumberSequence
from organization.models import Department, Location
from procurement.models import PurchaseRequisition

User = get_user_model()


class RoleMigrationTests(TestCase):
    def test_seed_roles_is_idempotent_and_assigns_each_existing_role(self):
        user = User.objects.create_user(
            email="legacy@example.com",
            username="Legacy",
            department="Operations",
            role="asset_officer",
            password="Strong-test-password-964!",
        )
        first = seed_system_roles()
        second = seed_system_roles()
        self.assertEqual(len(first), 9)
        self.assertEqual(Role.objects.count(), 9)
        self.assertEqual(len(second), 9)
        self.assertTrue(UserRole.objects.filter(user=user, role__code="asset_officer").exists())


class AssetDomainTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser(
            email="domain-admin@example.com",
            username="Domain Admin",
            department="Operations",
            password="Strong-domain-password-964!",
        )
        self.category = Category.objects.create(name="Laptop", slug="laptop", tracking=Category.Tracking.INDIVIDUAL, tag_prefix="LTP-")

    def test_registration_sequences_tag_and_records_status_and_audit(self):
        asset = register_asset(category=self.category, name="Test laptop", actor=self.user)
        self.assertEqual(asset.tag, "LTP-000001")
        self.assertTrue(AssetStatusHistory.objects.filter(asset=asset, to_status=Asset.Status.IN_STOCK).exists())
        self.assertTrue(AuditLog.objects.filter(object_id=str(asset.pk), action=AuditLog.Action.CREATE).exists())
        self.assertEqual(NumberSequence.objects.get(key=f"asset:{self.category.pk}").next_value, 2)

    def test_stock_category_cannot_be_registered_as_asset(self):
        stock_category = Category.objects.create(name="Cables", slug="cables", tracking=Category.Tracking.STOCK)
        with self.assertRaises(ValidationError):
            register_asset(category=stock_category, name="Cable", actor=self.user)

    def test_attributes_include_parent_definitions_and_validate_ranges(self):
        parent = self.category
        child = Category.objects.create(name="Ultrabook", slug="ultrabook", parent=parent, tag_prefix="ULT-")
        FieldDefinition.objects.create(category=parent, code="ram_gb", label="RAM", data_type=FieldDefinition.DataType.INTEGER, required=True, minimum=4, maximum=128)
        asset = register_asset(category=child, name="Work laptop", actor=self.user, attributes={"ram_gb": 16})
        self.assertEqual(asset.attributes["ram_gb"], 16)
        with self.assertRaises(ValidationError):
            validate_attributes(category=child, attributes={"ram_gb": 2})

    def test_asset_tag_cannot_be_changed_after_creation(self):
        asset = register_asset(category=self.category, name="Test laptop", actor=self.user)
        asset.tag = "CHANGED"
        with self.assertRaises(ValidationError):
            asset.full_clean()

    def test_disposed_status_is_terminal_and_every_transition_is_recorded(self):
        asset = register_asset(category=self.category, name="Test laptop", actor=self.user)
        asset = transition_asset(asset_id=asset.pk, to_status=Asset.Status.DISPOSED, actor=self.user, reason="test disposal")
        self.assertEqual(asset.status, Asset.Status.DISPOSED)
        self.assertEqual(AssetStatusHistory.objects.filter(asset=asset).count(), 2)
        with self.assertRaises(ValidationError):
            transition_asset(asset_id=asset.pk, to_status=Asset.Status.IN_STOCK, actor=self.user, reason="return")


class ProcurementSchemaTests(TestCase):
    def test_procurement_models_can_be_imported_after_circular_initialization(self):
        self.assertIsNotNone(PurchaseRequisition)
