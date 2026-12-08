from django.urls import path

import digitalmeal.my_dm.datadonation.views.ddm as ddm_views
import digitalmeal.my_dm.datadonation.views.portability as port_views

app_name = "datadonation"
urlpatterns = [
    path(
        "get-data/",
        ddm_views.DonationViewDDM.as_view(),
        name="datadonation_ddm",
    ),
    path(
        "connect/",
        port_views.PortabilityEntryView.as_view(),
        name="port_tt_connect",
    ),
    path(
        "connect/abort/",
        port_views.PortabilityAbortedView.as_view(),
        name="port_tt_aborted",
    ),
    path(
        "connect/await/",
        port_views.PortabilityWaitingView.as_view(),
        name="port_tt_await_data",
    ),
    path(
        "connect/check/",
        port_views.CheckDownloadAvailabilityView.as_view(),
        name="port_tt_check_data",
    ),
    path(
        "connect/review/",
        port_views.PortabilityReviewView.as_view(),
        name="port_tt_review_data",
    ),
    path(
        "connect/review/test/",
        port_views.PortabilityReviewTestView.as_view(),
        name="port_tt_review_data_test",
    ),
]
