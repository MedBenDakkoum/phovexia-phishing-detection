from django.urls import path

from .views import (
    QuickCheckDetailView,
    QuickCheckView,
    ScanDetailView,
    ScanListCreateView,
    ScanQuotaView,
    ScanScreenshotView,
)

urlpatterns = [
    path("scans/", ScanListCreateView.as_view(), name="scan-list"),
    path("scans/quota/", ScanQuotaView.as_view(), name="scan-quota"),
    path(
        "scans/<uuid:public_id>/screenshot/",
        ScanScreenshotView.as_view(),
        name="scan-screenshot",
    ),
    path("scans/<uuid:public_id>/", ScanDetailView.as_view(), name="scan-detail"),
    path("quick-check/", QuickCheckView.as_view(), name="quick-check"),
    path(
        "quick-check/<uuid:public_id>/",
        QuickCheckDetailView.as_view(),
        name="quick-check-detail",
    ),
]

# by ip
