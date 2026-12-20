"""hireai_web URL Configuration"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from core.views import home_view, about_view

urlpatterns = [
    # Admin
    path("admin/", admin.site.urls),

    # Core (landing page)
    path("", home_view, name="core_home"),
    path("about/", about_view, name="about"),

    # Auth (allauth)
    path("accounts/", include("allauth.urls")),

    # Applications (our core feature)
    path("apps/", include("applications.urls", namespace="applications")),
]

# Serve media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)