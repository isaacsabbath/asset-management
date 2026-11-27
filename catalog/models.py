from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.text import slugify

from core.models import TimeStampedModel


class Category(TimeStampedModel):
    class Tracking(models.TextChoices):
        INDIVIDUAL = "individual", "Individually tracked"
        STOCK = "stock", "Stock tracked"

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120)
    parent = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="children")
    tracking = models.CharField(max_length=12, choices=Tracking.choices, default=Tracking.INDIVIDUAL)
    tag_prefix = models.CharField(max_length=20, blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["parent", "slug"], name="catalog_unique_category_slug_parent")]

    def clean(self):
        super().clean()
        if self.parent_id and self.parent_id == self.pk:
            raise ValidationError({"parent": "A category cannot be its own parent."})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class FieldDefinition(TimeStampedModel):
    class DataType(models.TextChoices):
        TEXT = "text", "Text"
        INTEGER = "integer", "Integer"
        DECIMAL = "decimal", "Decimal"
        BOOLEAN = "boolean", "Boolean"
        DATE = "date", "Date"
        CHOICE = "choice", "Choice"

    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="field_definitions")
    code = models.SlugField(max_length=80)
    label = models.CharField(max_length=120)
    data_type = models.CharField(max_length=12, choices=DataType.choices, default=DataType.TEXT)
    required = models.BooleanField(default=False)
    choices = models.JSONField(default=list, blank=True)
    minimum = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    maximum = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    unique_value = models.BooleanField(default=False)
    position = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["position", "label"]
        constraints = [models.UniqueConstraint(fields=["category", "code"], name="catalog_unique_field_code_category")]

    def clean(self):
        super().clean()
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValidationError({"maximum": "Maximum must be greater than or equal to minimum."})
        if self.data_type == self.DataType.CHOICE and not isinstance(self.choices, list):
            raise ValidationError({"choices": "Choices must be a list."})

    def __str__(self):
        return f"{self.category}: {self.label}"


class Brand(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True)
    website = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class AssetModel(TimeStampedModel):
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="models")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="models")
    name = models.CharField(max_length=150)
    model_number = models.CharField(max_length=120, blank=True)
    specifications = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["brand__name", "name"]
        constraints = [models.UniqueConstraint(fields=["brand", "category", "name"], name="catalog_unique_asset_model")]

    def __str__(self):
        return f"{self.brand} {self.name}"
