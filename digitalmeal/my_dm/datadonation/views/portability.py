from ddm.datadonation.models import FileUploader
from ddm.participation.services import UploaderConfigService
from django.contrib.auth.mixins import UserPassesTestMixin
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.views.generic import TemplateView

from digitalmeal.my_dm.datadonation.views.ddm import DonationViewDDM
from digitalmeal.my_dm.profiles.mixins import LoginAndProfileRequiredMixin
from digitalmeal.my_dm.userflow.sessions import AddUserflowSessionMixin
from digitalmeal.shared.portability import views as port_views


class PortabilityEntryView(LoginAndProfileRequiredMixin, port_views.TikTokAuthView):
    template_name = "datadonation/portability/tiktok_auth.html"


class PortabilityWaitingView(
    LoginAndProfileRequiredMixin,
    AddUserflowSessionMixin,
    port_views.TikTokAwaitDataDownloadView,
):
    # Note: For testing purposes, view can inherit (circumvents portability session
    # authentication):
    # from django.views.generic import TemplateView  # noqa: ERA001
    # port_views.PortabilitySessionMixin,
    # TemplateView,

    template_name = "datadonation/portability/tiktok_await_download.html"

    def validate_userflow_session(
        self, request, *args, **kwargs
    ) -> HttpResponseRedirect | None:
        """Redirect to report if statistics request ID in session."""
        userflow_session = self.userflow_session.get()
        if getattr(userflow_session, "request_id", None):
            return HttpResponseRedirect(reverse("mdm:userflow:reports:tiktok_report"))
        return None


class CheckDownloadAvailabilityView(port_views.TikTokCheckDownloadAvailabilityView):
    """Returns appropriate status for the download availability.

    Returns rendered html partial and intended to be called by an HTMX component.
    """

    template_name = None  # Note: is assigned in get_context_data

    template_pending = (
        "datadonation/portability/await_partials/_data_download_pending_msg.html"
    )
    template_success = (
        "datadonation/portability/await_partials/_data_download_available_msg.html"
    )
    template_error = (
        "datadonation/portability/await_partials/_data_download_error_msg.html"
    )
    template_expired = (
        "datadonation/portability/await_partials/_data_download_expired_msg.html"
    )


class PortabilityReviewView(
    port_views.AuthenticationRequiredMixin,
    port_views.ActiveAccessTokenRequiredMixin,
    port_views.PortabilitySessionMixin,
    DonationViewDDM,
):
    template_name = "datadonation/portability/tiktok_review.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        mock_download = False  # Note: Can be set to True for testing purposes
        if mock_download:
            download_url = reverse("tiktok_download_mock_data")
        else:
            download_url = reverse("tiktok_download_data")

        context["tiktok_download_url"] = download_url
        context["fail_redirect_url"] = reverse(
            "mdm:userflow:datadonation:port_tt_await_data"
        )
        context["portability_view"] = True
        return context

    def get_uploader_configs(self) -> list:
        """Overwritten to remove instructions from FileUploader."""
        project_uploaders = FileUploader.objects.filter(project=self.object)
        configs = UploaderConfigService.create_configs(
            project_uploaders, self.participant
        )
        # Remove Instructions
        for uploader in configs:
            uploader["instructions"] = []
        return configs


class PortabilityReviewTestView(UserPassesTestMixin, DonationViewDDM):
    template_name = "datadonation/portability/tiktok_review.html"

    def test_func(self) -> bool:
        return self.request.user.is_superuser

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        download_url = reverse("tiktok_download_mock_data")

        context["tiktok_download_url"] = download_url
        context["fail_redirect_url"] = reverse(
            "mdm:userflow:datadonation:port_tt_await_data"
        )

        context["portability_view"] = True
        return context

    def get_uploader_configs(self) -> list:
        """Overwritten to remove instructions from FileUploader."""
        project_uploaders = FileUploader.objects.filter(project=self.object)
        configs = UploaderConfigService.create_configs(
            project_uploaders, self.participant
        )
        # Remove Instructions
        for uploader in configs:
            uploader["instructions"] = []
        return configs


class PortabilityAbortedView(LoginAndProfileRequiredMixin, TemplateView):
    """Displayed to users who abort the portability flow.

    Users can abort the flow by clicking on "cancel" on TikTok's authentication
    page.
    """

    template_name = "datadonation/portability/participation_aborted.html"
