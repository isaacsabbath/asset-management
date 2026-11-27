import logging
import secrets
import string

from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rest_framework_simplejwt.tokens import RefreshToken

from .models import User

from .serializers import (
    UserSerializer,
    AdminCreateUserSerializer,
    LoginSerializer,
    ChangePasswordSerializer,
)



logger = logging.getLogger(__name__)


# --------------------------------------------------
# SERVER-RENDERED AUTHENTICATION PAGES
# --------------------------------------------------

def login_page(request):
    if request.user.is_authenticated:
        if request.user.must_change_password:
            return redirect("change-password")
        return redirect("role-dashboard-page", role=request.user.role)

    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        user = authenticate(request, email=email, password=password)

        if user is None:
            messages.error(request, "Invalid email or password.")
        else:
            auth_login(request, user)
            if user.must_change_password:
                return redirect("change-password")
            return redirect("role-dashboard-page", role=user.role)

    return render(request, "Users/login.html")


@login_required(login_url="login")
def change_password_page(request):
    user = request.user

    if request.method == "POST":
        current_password = request.POST.get("current_password", "")
        new_password = request.POST.get("new_password", "")
        confirm_password = request.POST.get("confirm_password", "")

        if not user.check_password(current_password):
            messages.error(request, "The current password is incorrect.")
        elif new_password != confirm_password:
            messages.error(request, "The new passwords do not match.")
        else:
            try:
                validate_password(new_password, user=user)
            except ValidationError as error:
                for message in error.messages:
                    messages.error(request, message)
            else:
                user.set_password(new_password)
                user.must_change_password = False
                user.save(update_fields=["password", "must_change_password"])
                update_session_auth_hash(request, user)
                messages.success(request, "Your password has been updated.")
                return redirect("role-dashboard-page", role=user.role)

    return render(request, "Users/change_password.html")


@login_required(login_url="login")
def role_dashboard_page(request, role=None):
    user = request.user

    if user.must_change_password:
        return redirect("change-password")

    if role is None:
        return redirect("role-dashboard-page", role=user.role)

    if role != user.role:
        return redirect("role-dashboard-page", role=user.role)

    dashboard = RoleDashboardView.ROLE_DASHBOARDS.get(user.role)
    if dashboard is None:
        return HttpResponseForbidden("No dashboard is configured for your account.")

    return render(request, "Users/dashboard.html", {
        "dashboard": dashboard,
        "role_label": dict(User.RoleChoices.choices).get(user.role),
    })


def logout_page(request):
    if request.method == "POST":
        auth_logout(request)
        return redirect("login")
    return redirect("login")


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def generate_temp_password(length=16):

    alphabet = string.ascii_letters + string.digits + "!@#$%"

    while True:

        password = "".join(
            secrets.choice(alphabet)
            for _ in range(length)
        )

        if (
            any(c.islower() for c in password)
            and any(c.isupper() for c in password)
            and any(c.isdigit() for c in password)
            and any(c in "!@#$%" for c in password)
        ):

            return password




def generate_jwt_tokens(user):

    refresh = RefreshToken.for_user(user)

    refresh["role"] = user.role
    refresh["email"] = user.email

    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
    }


# --------------------------------------------------
# SUPER ADMIN ACCOUNT MANAGEMENT
# --------------------------------------------------

class AdminUserManagementView(viewsets.ViewSet):

    permission_classes = [
        IsAuthenticated,
    ]

    @action(
        detail=False,
        methods=["post"],
        url_path="create-user"
    )
    def create_user(self, request):

        serializer = AdminCreateUserSerializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)

        temporary_password = generate_temp_password()

        try:

            with transaction.atomic():

                user = serializer.save(
                    is_active=True,
                    is_staff=False,
                    must_change_password=True,
                )

                user.set_password(temporary_password)

                user.save(
                    update_fields=["password"]
                )

                logger.info(
                    "Account created: user=%s admin=%s",
                    user.id,
                    request.user.id
                )

        except Exception:

            logger.exception("Account creation failed.")

            return Response(
                {"error": "Unable to create account."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        return Response(
            {
                "message": "Account created successfully.",
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


    @action(
        detail=False,
        methods=["get"],
        url_path="list-users"
    )
    def list_users(self, request):

        users = User.objects.exclude(
            role=User.RoleChoices.ASSET_ADMINISTRATOR
        ).order_by("-created_at")

        serializer = UserSerializer(
            users,
            many=True
        )

        return Response({
            "count": users.count(),
            "users": serializer.data,
        })

    @action(
        detail=True,
        methods=["patch"],
        url_path="deactivate"
    )
    def deactivate_user(self, request, pk=None):

        user = User.objects.filter(pk=pk).first()

        if not user:

            return Response(
                {"error": "User not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        user.is_active = False

        user.save(update_fields=["is_active"])

        return Response({
            "message": "User account deactivated."
        })

    @action(
        detail=True,
        methods=["patch"],
        url_path="activate"
    )
    def activate_user(self, request, pk=None):

        user = User.objects.filter(pk=pk).first()

        if not user:

            return Response(
                {"error": "User not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        user.is_active = True

        user.save(update_fields=["is_active"])

        return Response({
            "message": "User account activated."
        })


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

class LoginView(viewsets.ViewSet):

    permission_classes = [AllowAny]

    @action(
        detail=False,
        methods=["post"],
        url_path="login"
    )
    def login_user(self, request):

        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]
        tokens = generate_jwt_tokens(user)

        return Response(
            {
                "success": True,
                "message": "Login successful.",
                "access": tokens["access"],
                "refresh": tokens["refresh"],
                "must_change_password": user.must_change_password,
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


# --------------------------------------------------
# PASSWORD SETUP AND PASSWORD CHANGE
# --------------------------------------------------

class ChangePasswordView(viewsets.ViewSet):

    permission_classes = [IsAuthenticated]

    @action(
        detail=False,
        methods=["post"],
        url_path="change-password"
    )
    def change_password(self, request):

        user = request.user

        serializer = ChangePasswordSerializer(
            data=request.data,
            context={"request": request},
        )

        serializer.is_valid(raise_exception=True)

        new_password = serializer.validated_data["new_password"]

        try:

            validate_password(new_password, user=user)

        except ValidationError as error:

            return Response(
                {"password": error.messages},
                status=status.HTTP_400_BAD_REQUEST
            )

        user.set_password(new_password)

        user.must_change_password = False

        user.save(
            update_fields=[
                "password",
                "must_change_password",
            ]
        )

        if request.auth is None:
            update_session_auth_hash(request, user)

        return Response(
            {
                "success": True,
                "message": "Password updated successfully.",
                "must_change_password": False,
            },
            status=status.HTTP_200_OK
        )


# --------------------------------------------------
# PROFILE
# --------------------------------------------------

class MeView(viewsets.ViewSet):

    permission_classes = [IsAuthenticated]

    @action(
        detail=False,
        methods=["get"],
        url_path="me"
    )
    def me(self, request):

        return Response({"user": UserSerializer(request.user).data})


# --------------------------------------------------
# ROLE DASHBOARD
# --------------------------------------------------

class RoleDashboardView(APIView):
    permission_classes = [IsAuthenticated]

    ROLE_DASHBOARDS = {
        User.RoleChoices.SUPER_ADMIN: {
            "title": "Super Admin Dashboard",
            "responsibilities": [
                "Manage user accounts and role assignments",
                "Oversee system configuration and access",
            ],
            "actions": ["Create user", "Manage users", "Review system activity"],
        },
        User.RoleChoices.ASSET_ADMINISTRATOR: {
            "title": "Asset Administrator Dashboard",
            "responsibilities": [
                "Own and maintain asset configuration",
                "Monitor register quality",
                "Administer asset lifecycle events",
            ],
            "actions": ["Configure asset types", "Review register quality", "Manage lifecycle administration"],
        },
        User.RoleChoices.ASSET_OFFICER: {
            "title": "Asset Officer Dashboard",
            "responsibilities": [
                "Register assets",
                "Manage allocations, returns, transfers and stock",
                "Complete asset verification",
            ],
            "actions": ["Register asset", "Allocate asset", "Process return or transfer", "Verify asset"],
        },
        User.RoleChoices.IT_SUPPORT: {
            "title": "IT Support Dashboard",
            "responsibilities": [
                "Maintain technical asset information",
                "Manage IT maintenance",
                "Track IT incidents and warranty details",
            ],
            "actions": ["Update technical details", "Schedule maintenance", "Create or resolve incident"],
        },
        User.RoleChoices.PROCUREMENT_OFFICER: {
            "title": "Procurement Officer Dashboard",
            "responsibilities": [
                "Manage requisitions",
                "Manage suppliers and local purchase orders",
                "Process goods receipts",
            ],
            "actions": ["Create requisition", "Manage supplier", "Create LPO", "Record goods receipt"],
        },
        User.RoleChoices.FINANCE_OFFICER: {
            "title": "Finance Officer Dashboard",
            "responsibilities": [
                "Review acquisition values",
                "Monitor depreciation and budgets",
                "Review financial disposal information",
            ],
            "actions": ["Review valuations", "Run depreciation report", "Review disposal financials"],
        },
        User.RoleChoices.APPROVER: {
            "title": "Approver Dashboard",
            "responsibilities": [
                "Review configured requests",
                "Approve or reject transactions",
                "Maintain approval decision history",
            ],
            "actions": ["View pending approvals", "Approve request", "Reject request", "View decision history"],
        },
        User.RoleChoices.EMPLOYEE: {
            "title": "Employee Dashboard",
            "responsibilities": [
                "View allocated assets and location",
                "Submit permitted requests",
                "Acknowledge handovers",
            ],
            "actions": ["View allocated assets", "Submit request", "Acknowledge handover"],
        },
        User.RoleChoices.AUDITOR: {
            "title": "Auditor Dashboard",
            "responsibilities": [
                "Review asset records",
                "Review transaction history",
                "Review supporting evidence",
            ],
            "actions": ["Browse asset records", "Review transactions", "View evidence"],
            "read_only": True,
        },
    }

    def get(self, request):
        if request.user.must_change_password:
            return Response(
                {"error": "Change your password before accessing the dashboard."},
                status=status.HTTP_403_FORBIDDEN,
            )

        role = request.user.role
        dashboard = self.ROLE_DASHBOARDS.get(role)

        if dashboard is None:
            return Response(
                {"error": "No dashboard is configured for this role."},
                status=status.HTTP_403_FORBIDDEN,
            )

        return Response(
            {
                "role": role,
                "role_label": dict(User.RoleChoices.choices).get(role),
                **dashboard,
            }
        )
