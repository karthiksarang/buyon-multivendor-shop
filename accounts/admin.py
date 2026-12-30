from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import Address, User, VendorProfile


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'role', 'is_active', 'is_staff')
    list_filter = ('role', 'is_active', 'is_staff')
    fieldsets = UserAdmin.fieldsets + (('Marketplace', {'fields': ('role', 'phone')}),)
    add_fieldsets = UserAdmin.add_fieldsets + (('Marketplace', {'fields': ('role', 'phone')}),)


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'user', 'city', 'pincode', 'label', 'is_default')
    list_filter = ('label', 'is_default', 'state')


@admin.register(VendorProfile)
class VendorProfileAdmin(admin.ModelAdmin):
    list_display = ('store_name', 'user', 'city', 'is_approved', 'commission_percent')
    list_filter = ('is_approved', 'state')
    search_fields = ('store_name', 'user__username', 'city')
    prepopulated_fields = {'slug': ('store_name',)}
