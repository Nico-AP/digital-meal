from ddm.datadonation.models import DonationInstruction
from django.test import TestCase
from django.urls import reverse

from digitalmeal.my_dm.datadonation.constants import TIKTOK_PROJECT_SLUG
from digitalmeal.my_dm.userflow.constants import USERFLOW_SESSION_KEY
from digitalmeal.shared.portability.tests.test_views import connect_tiktok
from digitalmeal.shared.tests.factories import (
    DonationBlueprintFactory,
    DonationProjectFactory,
    UserFactory,
)


class TestPortabilityWaitingView(TestCase):
    url = reverse("mdm:userflow:datadonation:port_tt_await_data")

    def setUp(self):
        self.client.force_login(UserFactory())
        connect_tiktok(self.client)

    def test_shows_waiting_page_without_requested_statistics(self):
        response = self.client.get(self.url)

        self.assertTemplateUsed(
            response, "datadonation/portability/tiktok_await_download.html"
        )

    def test_redirects_to_report_when_statistics_are_requested(self):
        session = self.client.session
        session[USERFLOW_SESSION_KEY] = {
            "statistics_requested": True,
            "request_id": "some-request",
        }
        session.save()

        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            reverse("mdm:userflow:reports:tiktok_report"),
            fetch_redirect_response=False,
        )


class ReviewViewTestMixin:
    """Sets up the TikTok project with an uploader that has instructions."""

    def setUp(self):
        blueprint = DonationBlueprintFactory(
            project=DonationProjectFactory(slug=TIKTOK_PROJECT_SLUG)
        )
        DonationInstruction.objects.create(
            text="Upload your file", file_uploader=blueprint.file_uploader
        )

    def assert_review_page(self, response, download_url):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["tiktok_download_url"], download_url)
        self.assertEqual(
            response.context["fail_redirect_url"],
            reverse("mdm:userflow:datadonation:port_tt_await_data"),
        )
        configs = response.context["uploader_configs"]
        self.assertEqual(len(configs), 1)
        self.assertEqual(configs[0]["instructions"], [])


class TestPortabilityReviewView(ReviewViewTestMixin, TestCase):
    def test_offers_tiktok_download_without_upload_instructions(self):
        self.client.force_login(UserFactory())
        connect_tiktok(self.client)

        response = self.client.get(
            reverse("mdm:userflow:datadonation:port_tt_review_data")
        )

        self.assert_review_page(response, reverse("tiktok_download_data"))


class TestPortabilityReviewTestView(ReviewViewTestMixin, TestCase):
    url = reverse("mdm:userflow:datadonation:port_tt_review_data_test")

    def test_offers_mock_download_to_superusers(self):
        self.client.force_login(UserFactory(is_superuser=True))

        response = self.client.get(self.url)

        self.assert_review_page(response, reverse("tiktok_download_mock_data"))

    def test_redirects_other_users_to_landing_page(self):
        self.client.force_login(UserFactory(is_staff=True))

        response = self.client.get(self.url)

        self.assertRedirects(response, "/", fetch_redirect_response=False)
