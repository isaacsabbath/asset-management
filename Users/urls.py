from django.urls import path

from .views import (
    ChangePasswordView,
    LoginView,
    MeView,
    RoleDashboardView,
    change_password_page,
    login_page,
    logout_page,
    role_dashboard_page,
)

urlpatterns = [
    path("", login_page, name="home"),
    path("login/", login_page, name="login"),
    path("logout/", logout_page, name="logout"),
    path("change-password/", change_password_page, name="change-password"),
    path("dashboard/", role_dashboard_page, name="role-dashboard"),
    path("dashboard/<str:role>/", role_dashboard_page, name="role-dashboard-page"),
    path("api/auth/login/", LoginView.as_view({"post": "login_user"}), name="api-login"),
    path("api/auth/change-password/", ChangePasswordView.as_view({"post": "change_password"}), name="api-change-password"),
    path("api/auth/me/", MeView.as_view({"get": "me"}), name="api-me"),
    path("api/dashboard/", RoleDashboardView.as_view(), name="api-role-dashboard"),
]
