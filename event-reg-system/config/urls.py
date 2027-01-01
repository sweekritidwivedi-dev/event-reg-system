from django.contrib import admin
from django.urls import include, path

from events.views import portal_view

urlpatterns = [
    path('', portal_view, name='portal'),
    path('admin/', admin.site.urls),
    path('api/', include('events.urls')),
    path('api-auth/', include('rest_framework.urls')),
]
