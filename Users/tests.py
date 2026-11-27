from django.test import TestCase
from django.urls import reverse

from rest_framework.test import APIClient

from .models import User


class AuthenticationPageTests(TestCase):
	def setUp(self):
		self.user = User.objects.create_user(
			email="employee@example.com",
			username="Test Employee",
			department="Operations",
			role=User.RoleChoices.EMPLOYEE,
			password="Initial-password-938!",
			must_change_password=False,
		)

	def test_login_redirects_to_user_role_dashboard(self):
		response = self.client.post(reverse("login"), {
			"email": self.user.email,
			"password": "Initial-password-938!",
		})

		self.assertRedirects(
			response,
			reverse("role-dashboard-page", args=[self.user.role]),
			fetch_redirect_response=False,
		)

		dashboard_response = self.client.get(response.url)
		self.assertEqual(dashboard_response.status_code, 200)
		self.assertContains(dashboard_response, "Employee Dashboard")

	def test_authentication_templates_render(self):
		self.assertEqual(self.client.get(reverse("login")).status_code, 200)
		self.client.force_login(self.user)
		self.assertEqual(self.client.get(reverse("change-password")).status_code, 200)
		self.assertEqual(
			self.client.get(reverse("role-dashboard-page", args=[self.user.role])).status_code,
			200,
		)

	def test_first_login_requires_password_change(self):
		self.user.must_change_password = True
		self.user.save(update_fields=["must_change_password"])

		response = self.client.post(reverse("login"), {
			"email": self.user.email,
			"password": "Initial-password-938!",
		})

		self.assertRedirects(
			response,
			reverse("change-password"),
			fetch_redirect_response=False,
		)

		response = self.client.post(reverse("change-password"), {
			"current_password": "Initial-password-938!",
			"new_password": "Brand-new-Password-483!",
			"confirm_password": "Brand-new-Password-483!",
		})

		self.user.refresh_from_db()
		self.assertFalse(self.user.must_change_password)
		self.assertTrue(self.user.check_password("Brand-new-Password-483!"))
		self.assertRedirects(
			response,
			reverse("role-dashboard-page", args=[self.user.role]),
			fetch_redirect_response=False,
		)

	def test_user_cannot_open_another_roles_dashboard(self):
		self.client.force_login(self.user)

		response = self.client.get(
			reverse("role-dashboard-page", args=[User.RoleChoices.SUPER_ADMIN])
		)

		self.assertRedirects(
			response,
			reverse("role-dashboard-page", args=[self.user.role]),
			fetch_redirect_response=False,
		)

	def test_api_login_uses_email_and_hashed_password(self):
		response = APIClient().post("/api/auth/login/", {
			"email": self.user.email,
			"password": "Initial-password-938!",
		}, format="json")

		self.assertEqual(response.status_code, 200)
		self.assertIn("access", response.data)


class EAMAdminDashboardTests(TestCase):
	def setUp(self):
		self.admin_user = User.objects.create_superuser(
			email="admin@example.com",
			username="EAM Admin",
			department="Administration",
			password="Secure-admin-password-953!",
		)

	def test_admin_index_shows_real_account_metrics_and_asset_empty_state(self):
		self.client.force_login(self.admin_user)

		response = self.client.get(reverse("admin:index"))

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.context["eam_metrics"]["users_total"], 1)
		self.assertEqual(response.context["eam_metrics"]["users_active"], 1)
		self.assertContains(response, "Dashboard values are calculated from registered records")
		self.assertContains(response, "No matching records")
		self.assertContains(response, "Accounts by role")
		self.assertEqual(response.context["eam_asset_dashboard"]["total"], 0)

	def test_staff_without_user_permission_does_not_receive_account_metrics(self):
		staff_user = User.objects.create_user(
			email="limited@example.com",
			username="Limited Staff",
			department="Operations",
			password="Secure-limited-password-953!",
			is_staff=True,
		)
		self.client.force_login(staff_user)

		response = self.client.get(reverse("admin:index"))

		self.assertEqual(response.status_code, 200)
		self.assertIsNone(response.context["eam_metrics"])
		self.assertContains(response, "permission protected")
