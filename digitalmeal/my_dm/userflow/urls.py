from django.urls import include, path

from digitalmeal.my_dm.userflow import views

app_name = "userflow"
urlpatterns = [
    path(
        "",
        views.LandingPageView.as_view(),
        name="landing_page",
    ),
    path(
        "overview/",
        views.OverviewView.as_view(),
        name="overview",
    ),
    path("resume/<uuid:request_id>", views.UserflowResumeView.as_view(), name="resume"),
    path("reset/", views.UserflowResetView.as_view(), name="reset"),
    path(
        "portability/callback/",
        views.PortabilityCallbackRouterView.as_view(),
        name="portability_callback_router",
    ),
    path(
        "portability/auth-router/",
        views.PortabilityAuthRetryRouterView.as_view(),
        name="portability_auth_router",
    ),
    path(
        "portability/abort-router/",
        views.PortabilityAbortRouterView.as_view(),
        name="portability_abort_router",
    ),
    path(
        "portability/failed-router/",
        views.PortabilityFailedRouterView.as_view(),
        name="portability_failed_router",
    ),
    path(
        "",
        include("digitalmeal.my_dm.profiles.urls", namespace="profiles"),
    ),
    path(
        "",
        include("digitalmeal.my_dm.datadonation.urls", namespace="datadonation"),
    ),
    path(
        "",
        include("digitalmeal.my_dm.questionnaire.urls", namespace="questionnaire"),
    ),
    path(
        "",
        include("digitalmeal.my_dm.reports.urls", namespace="reports"),
    ),
    path(
        "",
        include("digitalmeal.my_dm.studies.urls", namespace="studies"),
    ),
]
