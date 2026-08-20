from django.contrib import admin
from django.conf import settings
from django.urls import include, path, re_path
from django.views.static import serve
from core.views import frontend


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("core.urls")),
    re_path(
        r"^assets/(?P<path>.*)$",
        serve,
        {"document_root": settings.WES_PORTAL_DIST_DIR / "assets"},
    ),
    re_path(
        r"^static/(?P<path>.*)$",
        serve,
        {"document_root": settings.STATIC_ROOT},
    ),
    re_path(r"^(?!api/|admin/|assets/|static/).*$", frontend, name="frontend"),
]
