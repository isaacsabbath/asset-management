from django.contrib import admin

from .models import AssetModel, Brand, Category, FieldDefinition


class FieldDefinitionInline(admin.TabularInline):
    model = FieldDefinition
    extra = 0
    fields = ("label", "code", "data_type", "required", "unique_value", "position", "is_active")
    prepopulated_fields = {"code": ("label",)}


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "parent", "tracking", "tag_prefix", "is_active")
    list_filter = ("tracking", "is_active")
    search_fields = ("name", "slug", "tag_prefix")
    prepopulated_fields = {"slug": ("name",)}
    autocomplete_fields = ("parent",)
    list_select_related = ("parent",)
    readonly_fields = ("created_at", "updated_at")
    inlines = (FieldDefinitionInline,)


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ("name", "website", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(AssetModel)
class AssetModelAdmin(admin.ModelAdmin):
    list_display = ("name", "brand", "category", "model_number", "is_active")
    list_filter = ("is_active", "category", "brand")
    search_fields = ("name", "model_number", "brand__name")
    autocomplete_fields = ("brand", "category")
    list_select_related = ("brand", "category")
    readonly_fields = ("created_at", "updated_at")


@admin.register(FieldDefinition)
class FieldDefinitionAdmin(admin.ModelAdmin):
    list_display = ("label", "category", "code", "data_type", "required", "position", "is_active")
    list_filter = ("data_type", "required", "is_active", "category")
    search_fields = ("label", "code", "category__name")
    autocomplete_fields = ("category",)
    list_select_related = ("category",)
    readonly_fields = ("created_at", "updated_at")
