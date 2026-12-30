from django.contrib import admin
from .models import Brand, Category, PriceHistory, Product, ProductImage, ProductVariant, Review, ReviewMedia


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 1


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'parent', 'slug')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'vendor', 'category', 'mrp', 'selling_price', 'is_active', 'is_approved')
    list_filter = ('is_active', 'is_approved', 'category', 'brand')
    search_fields = ('name', 'vendor__store_name')
    prepopulated_fields = {'slug': ('name',)}
    inlines = [ProductImageInline, ProductVariantInline]


admin.site.register(PriceHistory)
admin.site.register(Review)
admin.site.register(ReviewMedia)
