from django import template

from core.nav_counts import cached_count

register = template.Library()


@register.simple_tag
def get_asset_count():
    """Total number of registered assets (cached for a minute)."""
    from Assets.models import Asset

    return cached_count("assets.asset", Asset.objects.count) or 0
