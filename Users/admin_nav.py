"""Sidebar navigation for the EAM admin.

The structure below is declarative: groups contain items, and an item points
at a registered model (``"app_label.modelname"``) or at a named URL. Everything
is resolved against the admin site at request time, so:

* items for models that are not installed or not registered are skipped,
* items the user may not view are skipped,
* empty groups are skipped,
* the group that contains the current page is opened.

Icons are Font Awesome 5 *solid* class names (``fas fa-...``).
"""
from django.apps import apps
from django.urls import NoReverseMatch, reverse

from core.nav_counts import cached_count

NAV_TOP = [
    {"label": "Dashboard", "url_name": "index", "icon": "fa-th-large"},
]

NAV_GROUPS = [
    {
        "key": "assets",
        "label": "Assets",
        "icon": "fa-laptop",
        "items": [
            {"label": "Assets", "model": "Assets.asset", "icon": "fa-laptop", "badge": True},
            {"label": "Categories", "model": "Assets.assetcategory", "icon": "fa-tags"},
            {"label": "Attribute definitions", "model": "Assets.assetattributedefinition", "icon": "fa-sliders-h"},
            {"label": "Movements", "model": "Assets.assetmovement", "icon": "fa-exchange-alt"},
            {"label": "Departments", "model": "Assets.department", "icon": "fa-sitemap"},
            {"label": "Locations", "model": "Assets.location", "icon": "fa-map-marker-alt"},
        ],
    },
    {
        "key": "operations",
        "label": "Operations",
        "icon": "fa-tools",
        "items": [
            {"label": "Maintenance", "model": "Assets.maintenancerecord", "icon": "fa-wrench", "badge": True},
            {"label": "Stocktakes", "model": "Assets.stocktake", "icon": "fa-clipboard-list"},
            {"label": "Verification", "model": "Assets.verificationrecord", "icon": "fa-clipboard-check"},
            {"label": "Activity log", "model": "Assets.assetactivity", "icon": "fa-history"},
        ],
    },
    {
        "key": "procurement",
        "label": "Procurement",
        "icon": "fa-shopping-cart",
        "items": [
            {"label": "Suppliers", "model": "Assets.supplier", "icon": "fa-truck"},
            {"label": "Requests", "model": "Assets.procurementrequest", "icon": "fa-file-signature", "badge": True},
            {"label": "Purchase orders", "model": "Assets.purchaseorder", "icon": "fa-file-invoice"},
            {"label": "Goods receipts", "model": "Assets.goodsreceipt", "icon": "fa-dolly"},
            {"label": "Depreciation", "model": "Assets.depreciationrecord", "icon": "fa-chart-line"},
        ],
    },
    {
        "key": "organization",
        "label": "Organization (v2)",
        "icon": "fa-building",
        "items": [
            {"label": "Departments", "model": "organization.department", "icon": "fa-sitemap"},
            {"label": "Locations", "model": "organization.location", "icon": "fa-map-marked-alt"},
            {"label": "Employees", "model": "organization.employeeprofile", "icon": "fa-id-badge"},
        ],
    },
    {
        "key": "catalog",
        "label": "Catalog (v2)",
        "icon": "fa-book",
        "items": [
            {"label": "Categories", "model": "catalog.category", "icon": "fa-tags"},
            {"label": "Brands", "model": "catalog.brand", "icon": "fa-copyright"},
            {"label": "Asset models", "model": "catalog.assetmodel", "icon": "fa-cube"},
            {"label": "Field definitions", "model": "catalog.fielddefinition", "icon": "fa-list-alt"},
        ],
    },
    {
        "key": "administration",
        "label": "Administration",
        "icon": "fa-user-shield",
        "items": [
            {"label": "Users", "model": "Users.user", "icon": "fa-users"},
            {"label": "Roles", "model": "Users.role", "icon": "fa-shield-alt"},
            {"label": "Role assignments", "model": "Users.userrole", "icon": "fa-user-tag"},
            {"label": "Approval limits", "model": "Users.approvallimit", "icon": "fa-balance-scale"},
            {"label": "Audit log", "model": "core.auditlog", "icon": "fa-fingerprint"},
            {"label": "Approval steps", "model": "core.approvalstep", "icon": "fa-check-double"},
            {"label": "Documents", "model": "core.documentreference", "icon": "fa-paperclip"},
            {"label": "Number sequences", "model": "core.numbersequence", "icon": "fa-sort-numeric-down"},
        ],
    },
]


def _badge_value(model_key, model):
    """Return the badge number for an item, or None for no badge."""
    if model_key == "Assets.asset":
        return cached_count("assets.asset", model._default_manager.count)
    if model_key == "Assets.maintenancerecord":
        status = model.Status
        return cached_count(
            "assets.maintenance.open",
            lambda: model._default_manager.filter(status__in=[status.SCHEDULED, status.IN_PROGRESS]).count(),
        )
    if model_key == "Assets.procurementrequest":
        return cached_count(
            "assets.procurement.submitted",
            lambda: model._default_manager.filter(status=model.Status.SUBMITTED).count(),
        )
    return None


def _resolve_model_item(item, request, admin_site):
    """Turn a ``model`` item into a renderable dict, or None to skip it."""
    try:
        model = apps.get_model(item["model"])
    except (LookupError, ValueError):
        return None  # app not installed
    model_admin = admin_site._registry.get(model)
    if model_admin is None:
        return None  # installed but not registered in the admin
    if not model_admin.has_module_permission(request) or not model_admin.has_view_permission(request):
        return None
    opts = model._meta
    try:
        url = reverse(f"{admin_site.name}:{opts.app_label}_{opts.model_name}_changelist")
    except NoReverseMatch:
        return None
    badge = _badge_value(item["model"], model) if item.get("badge") else None
    return {
        "label": item["label"],
        "icon": item["icon"],
        "url": url,
        "badge": badge or None,  # hide zero and unknown counts
    }


def build_nav(request, admin_site):
    """Return ``{"top": [...], "groups": [...]}`` for the sidebar template."""
    path = request.path

    def is_active(url):
        # Changelist URLs end with "/"; sub-pages (add/change) share the prefix.
        return path == url or path.startswith(url)

    top = []
    for item in NAV_TOP:
        try:
            url = reverse(f"{admin_site.name}:{item['url_name']}")
        except NoReverseMatch:
            continue
        top.append({"label": item["label"], "icon": item["icon"], "url": url, "active": path == url})

    groups = []
    for group in NAV_GROUPS:
        items = []
        for item in group["items"]:
            resolved = _resolve_model_item(item, request, admin_site) if "model" in item else None
            if resolved:
                resolved["active"] = is_active(resolved["url"])
                items.append(resolved)
        if not items:
            continue
        groups.append(
            {
                "key": group["key"],
                "label": group["label"],
                "icon": group["icon"],
                "items": items,
                "open": any(i["active"] for i in items),
            }
        )

    # Always keep exactly one group open so the menu never looks empty:
    # the one holding the current page, otherwise the first.
    if groups and not any(g["open"] for g in groups):
        groups[0]["open"] = True

    return {"top": top, "groups": groups}
