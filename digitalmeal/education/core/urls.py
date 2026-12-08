from django.urls import include, path

urlpatterns = [
    path("reports/", include("digitalmeal.education.reports.urls")),
    path("tool/", include("digitalmeal.education.tool.urls")),
    path("dashboard/", include("digitalmeal.education.dashboard.urls")),
    path("", include("digitalmeal.education.website.urls")),
]
