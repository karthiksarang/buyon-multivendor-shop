from django.urls import path
from accounts import views as auth_views
from . import views

urlpatterns = [
    path('', views.admin_dashboard, name='admin_dashboard'),
    path('login/', auth_views.admin_login, name='admin_login'),
    path('logout/', auth_views.admin_logout, name='admin_logout'),

    path('users/', views.admin_users, name='admin_users'),
    path('buyers/<int:pk>/toggle/', views.toggle_buyer_status, name='admin_toggle_buyer'),
    path('vendors/<int:pk>/approve/', views.approve_vendor, name='admin_approve_vendor'),
    path('vendors/<int:pk>/reject/', views.reject_vendor, name='admin_reject_vendor'),
    path('vendors/<int:pk>/commission/', views.update_vendor_commission, name='admin_vendor_commission'),

    path('catalog/', views.admin_catalog_meta, name='admin_catalog_meta'),
    path('catalog/categories/<int:pk>/edit/', views.edit_category, name='admin_category_edit'),
    path('catalog/categories/<int:pk>/delete/', views.delete_category, name='admin_category_delete'),
    path('catalog/brands/<int:pk>/edit/', views.edit_brand, name='admin_brand_edit'),
    path('catalog/brands/<int:pk>/delete/', views.delete_brand, name='admin_brand_delete'),

    path('products/', views.admin_products, name='admin_products'),
    path('products/<int:pk>/approve/', views.approve_product, name='admin_approve_product'),
    path('products/<int:pk>/reject/', views.reject_product, name='admin_reject_product'),
    path('products/<int:pk>/delete/', views.delete_product, name='admin_delete_product'),

    path('orders/', views.admin_orders, name='admin_orders'),
    path('orders/<int:order_id>/', views.admin_order_detail, name='admin_order_detail'),
    path('orders/<int:order_id>/payment/', views.update_payment_status, name='admin_order_payment'),

    path('payouts/', views.admin_payouts, name='admin_payouts'),
    path('payouts/create/', views.create_payout, name='admin_payout_create'),
    path('payouts/<int:pk>/paid/', views.mark_payout_paid, name='admin_payout_paid'),
    path('payouts/<int:pk>/delete/', views.delete_payout, name='admin_payout_delete'),

    path('reviews/', views.admin_reviews, name='admin_reviews'),
    path('reviews/<int:pk>/toggle/', views.toggle_review, name='admin_review_toggle'),
    path('reviews/<int:pk>/delete/', views.delete_review, name='admin_review_delete'),
]
