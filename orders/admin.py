from django.contrib import admin
from .models import Cart, CartItem, Order, OrderItem, SubOrder, VendorPayout, Wishlist


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'total_amount', 'payment_method', 'payment_status', 'created_at')
    list_filter = ('payment_method', 'payment_status')


@admin.register(SubOrder)
class SubOrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'order', 'vendor', 'subtotal', 'commission_amount', 'vendor_earning', 'status')
    list_filter = ('status', 'vendor')
    inlines = [OrderItemInline]


admin.site.register(Cart)
admin.site.register(CartItem)
admin.site.register(Wishlist)
admin.site.register(VendorPayout)
