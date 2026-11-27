from django.contrib import admin
from datetime import timedelta

from django.db.models import Count, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone
from django.urls import reverse

from Assets.models import (
    Asset,
    AssetActivity,
    AssetCategory,
    Department,
    DepreciationRecord,
    Location,
    MaintenanceRecord,
    ProcurementRequest,
    PurchaseOrder,
    VerificationRecord,
)
from .models import User


class EAMAdminSite(admin.AdminSite):
    site_header = "EAM Administration"
    site_title = "EAM"
    index_title = "Organization overview"

    def each_context(self, request):
        context = super().each_context(request)
        user = request.user
        if request.user.has_perm("Assets.view_assetcategory"):
            context["eam_sidebar_categories"] = list(
                AssetCategory.objects.filter(is_active=True).only("id", "name").order_by("name")[:20]
            )
        else:
            context["eam_sidebar_categories"] = []

        allowed_app_labels = {"Users", "Assets"}
        context["available_apps"] = [
            app for app in context.get("available_apps", [])
            if app.get("app_label") in allowed_app_labels
        ]

        sections = []

        def add_section(title, links, icon="□"):
            if links:
                sections.append({"title": title, "links": links, "icon": icon})

        if user.has_perm("Assets.view_asset"):
            asset_links = [{"label": "All assets", "url": reverse("admin:Assets_asset_changelist")}]
            if user.has_perm("Assets.add_asset"):
                asset_links.insert(0, {"label": "Register asset", "url": reverse("admin:Assets_asset_add")})
            asset_links.extend(
                {"label": category.name, "url": f"{reverse('admin:Assets_asset_changelist')}?category__id__exact={category.pk}"}
                for category in context["eam_sidebar_categories"]
            )
            add_section("Assets", asset_links, icon="📦")

        operations_links = []
        if user.has_perm("Assets.view_assetmovement"):
            operations_links.append({"label": "Transfers and movement history", "url": reverse("admin:Assets_assetmovement_changelist")})
        if user.has_perm("Assets.view_stocktake"):
            operations_links.append({"label": "Stocktakes", "url": reverse("admin:Assets_stocktake_changelist")})
        if user.has_perm("Assets.view_verificationrecord"):
            operations_links.append({"label": "Asset verification", "url": reverse("admin:Assets_verificationrecord_changelist")})
        add_section("Asset operations", operations_links, icon="⚙️")

        maintenance_links = []
        if user.has_perm("Assets.view_maintenancerecord"):
            maintenance_links.append({"label": "Maintenance overview", "url": reverse("admin:Assets_maintenancerecord_changelist")})
            maintenance_links.append({"label": "Overdue maintenance", "url": f"{reverse('admin:Assets_maintenancerecord_changelist')}?timing=overdue"})
        add_section("Maintenance", maintenance_links, icon="🛠️")

        organization_links = []
        for permission, label, route in (
            ("Assets.view_department", "Departments", "admin:Assets_department_changelist"),
            ("Assets.view_location", "Locations", "admin:Assets_location_changelist"),
            ("Users.view_user", "Employees and custodians", "admin:Users_user_changelist"),
        ):
            if user.has_perm(permission):
                organization_links.append({"label": label, "url": reverse(route)})
        add_section("Organization", organization_links, icon="🏢")

        context["eam_nav_sections"] = sections
        return context

    def index(self, request, extra_context=None):
        context = dict(extra_context or {})
        if request.user.has_perm("Users.view_user"):
            users = User.objects.all()
            context["eam_metrics"] = {
                "users_total": users.count(),
                "users_active": users.filter(is_active=True).count(),
                "users_password_reset": users.filter(must_change_password=True).count(),
                "users_by_role": [
                    {
                        "role": dict(User.RoleChoices.choices).get(row["role"], row["role"]),
                        "count": row["total"],
                    }
                    for row in users.values("role")
                    .annotate(total=Count("id"))
                    .order_by("-total", "role")
                ],
                "users_by_department": list(
                    users.values("department")
                    .annotate(total=Count("id"))
                    .order_by("-total", "department")[:6]
                ),
            }
        else:
            context["eam_metrics"] = None

        context["eam_asset_dashboard"] = self._asset_dashboard_context(request)

        return super().index(request, extra_context=context)

    def _asset_dashboard_context(self, request):
        user = request.user
        can_view_assets = user.has_perm("Assets.view_asset")
        if not can_view_assets:
            return None

        today = timezone.localdate()
        now = timezone.now()
        soon = today + timedelta(days=30)
        assets = Asset.objects.all()
        status_counts = {
            row["status"]: row["total"]
            for row in assets.values("status").annotate(total=Count("pk"))
        }

        def chart_rows(queryset, label_key):
            rows = list(queryset)
            maximum = max((row["total"] for row in rows), default=0)
            status_labels = dict(Asset.Status.choices)
            return [
                {
                    "label": status_labels.get(row[label_key], row[label_key]) if label_key == "status" else row[label_key] or "Unassigned",
                    "value": row["total"],
                    "percent": round(row["total"] * 100 / maximum) if maximum else 0,
                }
                for row in rows
            ]

        charts = [
            {
                "title": "Assets by category",
                "rows": chart_rows(
                    assets.values("category__name").annotate(total=Count("pk")).order_by("-total"),
                    "category__name",
                ),
            },
            {
                "title": "Assets by status",
                "rows": chart_rows(
                    assets.values("status").annotate(total=Count("pk")).order_by("-total"),
                    "status",
                ),
            },
            {
                "title": "Assets by location",
                "rows": chart_rows(
                    assets.values("location__name").annotate(total=Count("pk")).order_by("-total")[:8],
                    "location__name",
                ),
            },
            {
                "title": "Assets by department",
                "rows": chart_rows(
                    assets.values("department__name").annotate(total=Count("pk")).order_by("-total")[:8],
                    "department__name",
                ),
            },
            {
                "title": "Assets by manufacturer",
                "rows": chart_rows(
                    assets.exclude(manufacturer="").values("manufacturer").annotate(total=Count("pk")).order_by("-total")[:8],
                    "manufacturer",
                ),
            },
        ]

        acquisitions = list(
            assets.filter(acquisition_date__isnull=False)
            .annotate(month=TruncMonth("acquisition_date"))
            .values("month")
            .annotate(total=Count("pk"))
            .order_by("-month")[:12]
        )
        acquisitions.reverse()
        charts.append({"title": "Asset acquisitions by month", "rows": [
            {"label": row["month"].strftime("%b %Y"), "value": row["total"], "percent": row["total"]}
            for row in acquisitions
        ]})

        can_view_financials = user.has_perm("Assets.view_asset_financials")
        financial = assets.aggregate(
            acquisition_value=Sum("acquisition_cost"),
            current_book_value=Sum("current_book_value"),
        ) if can_view_financials else {"acquisition_value": None, "current_book_value": None}
        if can_view_financials and user.has_perm("Assets.view_depreciationrecord"):
            depreciation_rows = list(
                DepreciationRecord.objects.annotate(month=TruncMonth("period_end"))
                .values("month").annotate(total=Sum("depreciation_amount"))
                .order_by("-month")[:12]
            )
            depreciation_rows.reverse()
        else:
            depreciation_rows = []

        maintenance_due = []
        overdue_maintenance_count = 0
        upcoming_maintenance_count = 0
        if user.has_perm("Assets.view_maintenancerecord"):
            maintenance_due = list(
                MaintenanceRecord.objects.filter(
                    status__in=[MaintenanceRecord.Status.SCHEDULED, MaintenanceRecord.Status.IN_PROGRESS],
                    scheduled_for__isnull=False,
                    scheduled_for__lte=now + timedelta(days=30),
                ).select_related("asset").order_by("scheduled_for")[:8]
            )
            overdue_maintenance_count = MaintenanceRecord.objects.filter(
                status=MaintenanceRecord.Status.SCHEDULED,
                scheduled_for__lt=now,
            ).count()
            upcoming_maintenance_count = MaintenanceRecord.objects.filter(
                status=MaintenanceRecord.Status.SCHEDULED,
                scheduled_for__gte=now,
                scheduled_for__lte=now + timedelta(days=30),
            ).count()

        procurement = None
        if user.has_perm("Assets.view_procurementrequest"):
            procurement = {
                "pending_requests": ProcurementRequest.objects.filter(status=ProcurementRequest.Status.SUBMITTED).count(),
                "approved_requests": ProcurementRequest.objects.filter(status=ProcurementRequest.Status.APPROVED).count(),
                "active_orders": PurchaseOrder.objects.filter(status__in=[PurchaseOrder.Status.PLACED, PurchaseOrder.Status.PARTIALLY_RECEIVED]).count()
                if user.has_perm("Assets.view_purchaseorder") else None,
                "delayed_orders": PurchaseOrder.objects.filter(
                    status__in=[PurchaseOrder.Status.PLACED, PurchaseOrder.Status.PARTIALLY_RECEIVED],
                    expected_delivery__lt=today,
                ).count() if user.has_perm("Assets.view_purchaseorder") else None,
            }

        categories_count = AssetCategory.objects.count() if user.has_perm("Assets.view_assetcategory") else None
        departments_count = Department.objects.count() if user.has_perm("Assets.view_department") else None
        locations_count = Location.objects.count() if user.has_perm("Assets.view_location") else None
        pending_verification = VerificationRecord.objects.filter(result=VerificationRecord.Result.PENDING).count() if user.has_perm("Assets.view_verificationrecord") else None

        return {
            "total": assets.count(),
            "available": status_counts.get(Asset.Status.AVAILABLE, 0),
            "allocated": status_counts.get(Asset.Status.ALLOCATED, 0),
            "maintenance": status_counts.get(Asset.Status.MAINTENANCE, 0),
            "disposed": status_counts.get(Asset.Status.DISPOSED, 0),
            "categories": categories_count,
            "departments": departments_count,
            "locations": locations_count,
            "pending_verification": pending_verification,
            "expired_warranties": assets.filter(warranty_expiry__lt=today).count(),
            "expiring_warranties": assets.filter(warranty_expiry__gte=today, warranty_expiry__lte=soon).count(),
            "acquisition_value": financial["acquisition_value"],
            "current_book_value": financial["current_book_value"],
            "can_view_financials": can_view_financials,
            "charts": charts,
            "donut_charts": charts[:2],
            "depreciation": depreciation_rows,
            "maintenance_due": maintenance_due,
            "overdue_maintenance_count": overdue_maintenance_count,
            "upcoming_maintenance_count": upcoming_maintenance_count,
            "procurement": procurement,
            "recent_activity": list(AssetActivity.objects.select_related("actor", "asset")[:10])
            if user.has_perm("Assets.view_assetactivity") else None,
            "recent_assets": list(
                assets.filter(acquisition_date__isnull=False)
                .select_related("category")
                .order_by("-acquisition_date", "-created_at")[:8]
            ),
            "can_add_asset": user.has_perm("Assets.add_asset"),
            "can_view_assets": can_view_assets,
            "can_manage_maintenance": user.has_perm("Assets.add_maintenancerecord"),
            "can_create_procurement": user.has_perm("Assets.add_procurementrequest"),
            "can_start_stocktake": user.has_perm("Assets.add_stocktake"),
        }
