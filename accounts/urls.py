from django.urls import path
from . import views

urlpatterns = [
    path('register/', views.buyer_register, name='buyer_register'),
    path('login/', views.buyer_login, name='buyer_login'),
    path('logout/', views.buyer_logout, name='buyer_logout'),
    path('profile/', views.buyer_profile, name='buyer_profile'),
    path('addresses/', views.buyer_addresses, name='buyer_addresses'),
    path('addresses/add/', views.address_add, name='address_add'),
    path('addresses/<int:pk>/edit/', views.address_edit, name='address_edit'),
    path('addresses/<int:pk>/delete/', views.address_delete, name='address_delete'),
    path('addresses/<int:pk>/default/', views.address_set_default, name='address_set_default'),
]
