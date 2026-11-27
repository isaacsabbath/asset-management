import logging
import secrets
import string

from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.core.mail import send_mail
from django.conf import settings

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from rest_framework_simplejwt.tokens import RefreshToken

from .models import User

from .serializers import (
    UserSerializer,
    AdminCreateUserSerializer,
    LoginSerializer,
    ChangePasswordSerializer,
)


logger = logging.getLogger(__name__)


def generate_temp_password(length=16):
    alphabet = string.ascii_letters + string.digits + "!@#$%"
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(length))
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
# EMAIL SERVICE
# --------------------------------------------------

def send_temporary_password_email(recipient, full_name, temporary_password, login_url):
    """Send account credentials to a newly created user."""
    subject = "Your EAM temporary password"
    message = (
        f"Hello {full_name},\n\n"
        "An account has been created for you in the Enterprise Asset Management system.\n\n"
        f"Temporary password: {temporary_password}\n"
        f"Login here: {login_url}\n\n"
        "Please change this password after your first login."
    )

    return send_mail(
        subject=subject,
        message=message,
        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
        recipient_list=[recipient],
        fail_silently=False,
    )


class AdminUserManagementView(viewsets.ViewSet):
    permission_classes = [IsAuthenticated]

    @action(detail=False, methods=["post"], url_path="create-user")
    def create_user(self, request):
        serializer = AdminCreateUserSerializer(data=request.data)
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
                user.save(update_fields=["password"])

                # Send temporary password email
                send_temporary_password_email(
                    user.email,
                    user.get_full_name(),
                    temporary_password,
                    request.build_absolute_uri("/login/"),
                )
        except Exception:
            logger.exception("Account creation failed.")
            return Response(
                {"error": "Unable to create account."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                "message": "Account created successfully.",
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["get"], url_path="list-users")
    def list_users(self, request):
        users = User.objects.order_by("-created_at")
        serializer = UserSerializer(users, many=True)
        return Response({"count": users.count(), "users": serializer.data})

    @action(detail=True, methods=["patch"], url_path="deactivate")
    def deactivate_user(self, request, pk=None):
        user = User.objects.filter(pk=pk).first()

        if not user:
            return Response(
                {"error": "User not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        user.is_active = False

        user.save(update_fields=["is_active"])

        return Response({"message": "User account deactivated."})

    @action(detail=True, methods=["patch"], url_path="activate")
    def activate_user(self, request, pk=None):
        user = User.objects.filter(pk=pk).first()

        if not user:
            return Response(
                {"error": "User not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        user.is_active = True

        user.save(update_fields=["is_active"])

        return Response({"message": "User account activated."})


class LoginView(viewsets.ViewSet):
    permission_classes = [AllowAny]

    @action(detail=False, methods=["post"], url_path="login")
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


class ChangePasswordView(viewsets.ViewSet):
    permission_classes = [IsAuthenticated]

    @action(detail=False, methods=["post"], url_path="change-password")
    def change_password(self, request):
        user = request.user
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_password = serializer.validated_data["new_password"]

        try:
            validate_password(new_password, user=user)
        except ValidationError as error:
            return Response(
                {"password": error.messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(new_password)
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password", "updated_at"])

        if request.auth is None:
            update_session_auth_hash(request, user)

        return Response(
            {
                "success": True,
                "message": "Password updated successfully.",
                "must_change_password": False,
            },
            status=status.HTTP_200_OK,
        )


# --------------------------------------------------
# PROFILE
# --------------------------------------------------

class MeView(viewsets.ViewSet):

    permission_classes = [IsAuthenticated]

    @action(detail=False, methods=["get"], url_path="me")
    def me(self, request):
        return Response({"user": UserSerializer(request.user).data})
