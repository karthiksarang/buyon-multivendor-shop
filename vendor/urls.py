from django.urls import path
from accounts import views as auth_views
from . import views

urlpatterns = [
    path('', views.seller_dashboard, name='seller_dashboard'),
    path('products/', views.seller_products, name='seller_products'),
    path('products/add/', views.seller_product_add, name='seller_product_add'),
    path('products/<int:pk>/edit/', views.seller_product_edit, name='seller_product_edit'),
    path('products/<int:pk>/toggle-active/', views.seller_product_toggle, name='seller_product_toggle'),
    path('products/<int:pk>/delete/', views.seller_product_delete, name='seller_product_delete'),
    path('products/<int:pk>/images/upload/', views.seller_image_upload, name='seller_image_upload'),
    path('products/<int:pk>/images/<int:img_id>/primary/', views.seller_image_primary, name='seller_image_primary'),
    path('products/<int:pk>/images/<int:img_id>/delete/', views.seller_image_delete, name='seller_image_delete'),
    path('products/<int:pk>/variants/add/', views.seller_variant_add, name='seller_variant_add'),
    path('products/<int:pk>/variants/<int:var_id>/update/', views.seller_variant_update, name='seller_variant_update'),
    path('products/<int:pk>/variants/<int:var_id>/delete/', views.seller_variant_delete, name='seller_variant_delete'),
    path('orders/', views.seller_orders, name='seller_orders'),
    path('orders/<int:suborder_id>/', views.seller_order_detail, name='seller_order_detail'),
    path('orders/<int:suborder_id>/status/', views.seller_order_status, name='seller_order_status'),
    path('reviews/', views.seller_reviews, name='seller_reviews'),
    path('payouts/', views.seller_payouts, name='seller_payouts'),
    path('settings/', views.seller_settings, name='seller_settings'),
    path('register/', auth_views.seller_register, name='seller_register'),
    path('login/', auth_views.seller_login, name='seller_login'),
    path('logout/', auth_views.seller_logout, name='seller_logout'),
    path('pending-approval/', auth_views.seller_pending_approval, name='seller_pending_approval'),
]
