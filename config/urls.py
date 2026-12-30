from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('django-secret-admin/', admin.site.urls),
    path('hq-admin/', include('admin_panel.urls')),
    path('seller/', include('vendor.urls')),
    path('account/', include('accounts.urls')),
    path('orders/', include('orders.urls')),
    path('', include('catalog.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
