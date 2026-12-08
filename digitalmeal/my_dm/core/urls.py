from django.urls import include, path

app_name = "mdm"
# IMPORTANT: It is important that this stays fixed;
#  routing between DM and MDM depends on it.

urlpatterns = [
    path(
        "",
        include("digitalmeal.my_dm.userflow.urls", namespace="userflow"),
    ),
    path("", include("digitalmeal.my_dm.infopages.urls", namespace="infopages")),
]
