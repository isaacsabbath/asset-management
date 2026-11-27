"""Reusable mixin that shows a model's change form as vertical record tabs.

Usage::

    class AssetAdmin(TabbedChangeFormMixin, admin.ModelAdmin):
        def get_tab_counts(self, request, obj):
            return {"Maintenance history": obj.maintenance_records.count()}

Every fieldset and every inline becomes one tab. ``get_tab_counts`` may return
``{fieldset title: number}`` to show a count badge on a tab; inline tabs show
the number of saved rows automatically. See ``core/static/eam/js/eam_tabs.js``.
"""


class TabbedChangeFormMixin:
    change_form_template = "admin/eam/tabbed_change_form.html"

    def get_tab_counts(self, request, obj):
        """Return ``{fieldset title: int}`` for tabs that should show a badge."""
        return {}

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        counts = self.get_tab_counts(request, obj) if obj is not None else {}
        # Keep only real numbers so the template never emits unexpected values.
        context["eam_tab_counts"] = {str(k): int(v) for k, v in counts.items() if v is not None}
        return super().render_change_form(request, context, add=add, change=change, form_url=form_url, obj=obj)
