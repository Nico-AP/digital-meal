import json
from datetime import datetime, timedelta
from smtplib import SMTPException
from unittest.mock import patch

from django.core import mail
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

import digitalmeal.education.reports.utils.youtube.example_data as youtube_data
from digitalmeal.education.reports.views.base import (
    REPORT_TYPES,
    BlueprintReportMixin,
    SearchHistoryWordcloudMixin,
)
from digitalmeal.education.tool.tests.factories import (
    ClassroomFactory,
    ClassroomParticipantFactory,
)
from digitalmeal.shared.tests.factories import (
    DataDonationFactory,
    DonationBlueprintFactory,
    ParticipantFactory,
    UserFactory,
)


class TestReport(TestCase):
    """Tests ``Report``, using the YouTube class report as the entry point."""

    @classmethod
    def setUpTestData(cls):
        cls.classroom_expired = ClassroomFactory(expiry_date=timezone.now())

    def setUp(self):
        self.client.force_login(self.classroom_expired.owner)

    def test_expired_classroom_does_not_show_report(self):
        report_url = reverse(
            "youtube_class_report", kwargs={"url_id": self.classroom_expired.url_id}
        )
        expired_url = reverse(
            "class_expired", kwargs={"url_id": self.classroom_expired.url_id}
        )
        response = self.client.get(report_url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, expired_url)

    def test_unknown_classroom_returns_404(self):
        report_url = reverse("youtube_class_report", kwargs={"url_id": "unknown"})
        response = self.client.get(report_url)
        self.assertEqual(response.status_code, 404)

    def test_classroom_without_module_returns_404(self):
        classroom = ClassroomFactory(base_module=None)
        self.client.force_login(classroom.owner)

        response = self.client.get(
            reverse("youtube_class_report", kwargs={"url_id": classroom.url_id})
        )

        self.assertEqual(response.status_code, 404)


class TestClassReport(TestCase):
    """Tests ``ClassReport``, using the YouTube class report as the entry point."""

    @classmethod
    def setUpTestData(cls):
        cls.classroom = ClassroomFactory()
        cls.report_url = reverse(
            "youtube_class_report", kwargs={"url_id": cls.classroom.url_id}
        )

    def test_class_report_is_accessible_by_owner(self):
        self.client.force_login(self.classroom.owner)
        response = self.client.get(self.report_url)
        self.assertEqual(response.status_code, 200)

    def test_class_report_is_not_accessible_when_logged_out(self):
        login_url = reverse("account_login")
        response = self.client.get(self.report_url)
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, login_url + f"?next={self.report_url}")

    def test_class_report_is_not_accessible_to_non_owner(self):
        self.client.force_login(UserFactory())
        response = self.client.get(self.report_url)
        self.assertEqual(response.status_code, 403)

    def test_class_report_is_accessible_to_superuser_who_is_not_owner(self):
        self.client.force_login(UserFactory(is_superuser=True))
        response = self.client.get(self.report_url)
        self.assertEqual(response.status_code, 200)

    def test_class_report_only_includes_participants_of_this_classroom(self):
        own_participant = ClassroomParticipantFactory(classroom=self.classroom)
        # Another classroom using the same module, and thus the same project.
        ClassroomParticipantFactory(
            classroom=ClassroomFactory(base_module=self.classroom.base_module)
        )
        # A participant in another project that has this classroom's id.
        ParticipantFactory(url_parameter={"class": self.classroom.url_id})
        self.client.force_login(self.classroom.owner)

        response = self.client.get(self.report_url)

        self.assertEqual(list(response.context["object_list"]), [own_participant])


class TestGetDonationsIndividualMixin(TestCase):
    """Tests ``GetDonationsIndividualMixin``, using the YouTube individual watch
    history section as the entry point.
    """

    @classmethod
    def setUpTestData(cls):
        cls.classroom = ClassroomFactory(base_module__report_prefix="youtube")
        cls.watched_videos_bp = DonationBlueprintFactory(
            project=cls.classroom.get_related_donation_project(),
            name="Angesehene Videos",
        )

    def create_participant_with_donation(self, n_videos):
        participant = ClassroomParticipantFactory(classroom=self.classroom)
        now = timezone.now()
        watch_history = [
            {
                "title": f"Video {i}",
                "titleUrl": f"https://www.youtube.com/watch?v=video{i}",
                "time": (now - timedelta(days=i + 1)).isoformat(),
            }
            for i in range(n_videos)
        ]
        DataDonationFactory(
            participant=participant,
            blueprint=self.watched_videos_bp,
            data=watch_history,
        )
        return participant

    def test_section_only_contains_data_of_requested_participant(self):
        # The other participant donates first, so that a missing participant
        # filter would return their donation as the first one.
        self.create_participant_with_donation(n_videos=5)
        participant = self.create_participant_with_donation(n_videos=2)
        report_url = reverse(
            "youtube_individual_report_wh_sections",
            kwargs={
                "url_id": self.classroom.url_id,
                "participant_id": participant.external_id,
            },
        )

        response = self.client.get(report_url, headers={"hx-request": "true"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["stats_overall"]["n_videos"], 2)


class TestGetDonationsClassMixin(TestCase):
    """Tests ``GetDonationsClassMixin``, using the YouTube class watch history
    section as the entry point.
    """

    UNAVAILABLE_TEMPLATE = "reports/components/report_section_unavailable_class.html"

    @classmethod
    def setUpTestData(cls):
        cls.classroom = ClassroomFactory(base_module__report_prefix="youtube")
        cls.watched_videos_bp = DonationBlueprintFactory(
            project=cls.classroom.get_related_donation_project(),
            name="Angesehene Videos",
        )
        cls.watch_history = youtube_data.generate_synthetic_watch_history(
            datetime.now(), 10
        )["data"]
        cls.report_url = reverse(
            "youtube_class_report_wh_sections",
            kwargs={"url_id": cls.classroom.url_id},
        )

    def setUp(self):
        self.client.force_login(self.classroom.owner)
        self.htmx_headers = {"HTTP_HX-Request": "true"}

    def create_donations(self, n_participants):
        for participant in ClassroomParticipantFactory.create_batch(
            n_participants, classroom=self.classroom
        ):
            DataDonationFactory(
                participant=participant,
                blueprint=self.watched_videos_bp,
                data=self.watch_history,
            )

    def test_section_is_unavailable_with_four_donations(self):
        self.create_donations(4)

        response = self.client.get(self.report_url, **self.htmx_headers)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["wh_available"])
        self.assertTemplateUsed(response, self.UNAVAILABLE_TEMPLATE)

    def test_section_is_shown_with_five_donations(self):
        self.create_donations(5)

        response = self.client.get(self.report_url, **self.htmx_headers)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["wh_available"])
        self.assertTemplateNotUsed(response, self.UNAVAILABLE_TEMPLATE)


class TestIndividualReport(TestCase):
    """Tests ``IndividualReport``, using the YouTube individual report."""

    @classmethod
    def setUpTestData(cls):
        cls.classroom = ClassroomFactory()
        cls.participant = ClassroomParticipantFactory(classroom=cls.classroom)

    def get_report_url(self, participant_id, classroom=None):
        classroom = classroom or self.classroom
        return reverse(
            "youtube_individual_report",
            kwargs={"url_id": classroom.url_id, "participant_id": participant_id},
        )

    def test_is_shown_for_participant_of_classroom(self):
        response = self.client.get(self.get_report_url(self.participant.external_id))
        self.assertEqual(response.status_code, 200)

    def test_returns_404_for_unknown_participant(self):
        response = self.client.get(self.get_report_url("unknown"))
        self.assertEqual(response.status_code, 404)

    def test_returns_404_for_participant_without_class(self):
        participant = ParticipantFactory(
            project=self.classroom.get_related_donation_project(),
            url_parameter={},
        )
        response = self.client.get(self.get_report_url(participant.external_id))
        self.assertEqual(response.status_code, 404)

    def test_returns_404_for_participant_of_other_classroom(self):
        other_classroom = ClassroomFactory(base_module=self.classroom.base_module)
        participant = ClassroomParticipantFactory(classroom=other_classroom)
        response = self.client.get(self.get_report_url(participant.external_id))
        self.assertEqual(response.status_code, 404)

    @override_settings(DAYS_TO_DONATION_DELETION=30)
    def test_is_shown_on_last_day_before_expiry(self):
        participant = ClassroomParticipantFactory(
            classroom=self.classroom,
            start_time=timezone.now() - timedelta(days=30),
        )
        response = self.client.get(self.get_report_url(participant.external_id))
        self.assertEqual(response.status_code, 200)

    @override_settings(DAYS_TO_DONATION_DELETION=30)
    def test_redirects_to_report_expired_for_expired_report(self):
        participant = ClassroomParticipantFactory(
            classroom=self.classroom,
            start_time=timezone.now() - timedelta(days=31),
        )
        response = self.client.get(self.get_report_url(participant.external_id))
        self.assertRedirects(
            response, reverse("report_expired"), fetch_redirect_response=False
        )


class TestBlueprintReportMixin(SimpleTestCase):
    """Tests ``load_blueprint_donation_data`` and
    ``load_blueprint_variants_donation_data``.
    """

    BLUEPRINT_NAME = "Angesehene Videos"

    def create_mixin(self, donations):
        mixin = BlueprintReportMixin()
        mixin.donations = donations
        return mixin

    def test_returns_empty_list_when_blueprint_has_no_donations(self):
        mixin = self.create_mixin({self.BLUEPRINT_NAME: None})

        data = mixin.load_blueprint_donation_data(self.BLUEPRINT_NAME)

        self.assertEqual(data, [])

    def test_skips_class_donations_without_data(self):
        mixin = self.create_mixin(
            {
                self.BLUEPRINT_NAME: [
                    {"data": ["first"]},
                    {"data": None},
                    {"data": ["second"]},
                ]
            }
        )

        data = mixin.load_blueprint_donation_data(self.BLUEPRINT_NAME)

        self.assertEqual(data, [["first"], ["second"]])

    def test_individual_donation_data_is_returned(self):
        mixin = self.create_mixin({self.BLUEPRINT_NAME: {"data": ["entry"]}})

        data = mixin.load_blueprint_donation_data(self.BLUEPRINT_NAME)

        self.assertEqual(data, [["entry"]])

    def test_individual_donation_without_data_returns_empty_list(self):
        mixin = self.create_mixin({self.BLUEPRINT_NAME: {"data": None}})

        data = mixin.load_blueprint_donation_data(self.BLUEPRINT_NAME)

        self.assertEqual(data, [])

    def test_variants_are_combined_across_participants(self):
        mixin = self.create_mixin(
            {
                self.BLUEPRINT_NAME: [{"participant": 1, "data": ["first"]}],
                "watched_videos": [{"participant": 2, "data": ["second"]}],
            }
        )

        data = mixin.load_blueprint_variants_donation_data(
            [self.BLUEPRINT_NAME, "watched_videos"]
        )

        self.assertEqual(data, [["first"], ["second"]])

    def test_participant_with_several_variants_is_counted_once(self):
        mixin = self.create_mixin(
            {
                self.BLUEPRINT_NAME: [{"participant": 1, "data": ["preferred"]}],
                "watched_videos": [{"participant": 1, "data": ["other"]}],
            }
        )

        data = mixin.load_blueprint_variants_donation_data(
            [self.BLUEPRINT_NAME, "watched_videos"]
        )

        self.assertEqual(data, [["preferred"]])

    def test_variant_without_data_falls_back_to_next_variant(self):
        mixin = self.create_mixin(
            {
                self.BLUEPRINT_NAME: [{"participant": 1, "data": []}],
                "watched_videos": [{"participant": 1, "data": ["fallback"]}],
            }
        )

        data = mixin.load_blueprint_variants_donation_data(
            [self.BLUEPRINT_NAME, "watched_videos"]
        )

        self.assertEqual(data, [["fallback"]])

    def test_variants_accept_individual_donations(self):
        mixin = self.create_mixin(
            {
                self.BLUEPRINT_NAME: None,
                "watched_videos": {"participant": 1, "data": ["entry"]},
            }
        )

        data = mixin.load_blueprint_variants_donation_data(
            [self.BLUEPRINT_NAME, "watched_videos"]
        )

        self.assertEqual(data, [["entry"]])


class TestSearchHistoryWordcloudMixin(SimpleTestCase):
    def create_mixin(self, report_type, search_terms_per_participant):
        mixin = SearchHistoryWordcloudMixin()
        mixin.report_type = report_type
        mixin.sh_data = {
            "search_terms": [
                term for terms in search_terms_per_participant for term in terms
            ],
            "search_terms_separate": search_terms_per_participant,
        }
        return mixin

    def test_class_word_cloud_excludes_terms_of_a_single_participant(self):
        mixin = self.create_mixin(
            REPORT_TYPES["CLASS"], [["fussball", "schule"], ["fussball"]]
        )

        terms = mixin.get_terms_for_wordcloud()

        self.assertEqual(terms, ["fussball", "fussball"])

    def test_class_word_cloud_counts_repeated_terms_of_one_participant_once(self):
        mixin = self.create_mixin(
            REPORT_TYPES["CLASS"], [["schule", "schule"], ["fussball"]]
        )

        terms = mixin.get_terms_for_wordcloud()

        self.assertEqual(terms, [])

    def test_class_word_cloud_matches_terms_after_normalization(self):
        mixin = self.create_mixin(REPORT_TYPES["CLASS"], [["Fussball"], ["fussball "]])

        terms = mixin.get_terms_for_wordcloud()

        self.assertEqual(terms, ["fussball", "fussball"])

    def test_individual_word_cloud_keeps_all_terms(self):
        mixin = self.create_mixin(
            REPORT_TYPES["INDIVIDUAL"], [["fussball", "schule", "schule"]]
        )

        terms = mixin.get_terms_for_wordcloud()

        self.assertEqual(terms, ["fussball", "schule", "schule"])


@override_settings(ALLOWED_REPORT_DOMAINS=["test.dev"])
class TestSendReportLink(TestCase):
    EMAIL = "example@mail.com"
    LINK = "https://test.dev/report/abc123"

    @classmethod
    def setUpTestData(cls):
        cls.url = reverse("send_report_link")

    def post(self, payload):
        return self.client.post(
            self.url, json.dumps(payload), content_type="application/json"
        )

    def test_valid_request_sends_email_with_link(self):
        response = self.post({"email": self.EMAIL, "link": self.LINK})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.EMAIL])
        self.assertIn(self.LINK, mail.outbox[0].body)

    def test_invalid_json_returns_400(self):
        response = self.client.post(
            self.url, "not json", content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)

    def test_missing_email_returns_400(self):
        response = self.post({"link": self.LINK})
        self.assertEqual(response.status_code, 400)

    def test_invalid_email_returns_422(self):
        response = self.post({"email": "example@mail", "link": self.LINK})
        self.assertEqual(response.status_code, 422)

    def test_missing_link_returns_400(self):
        response = self.post({"email": self.EMAIL})
        self.assertEqual(response.status_code, 400)

    def test_link_with_unknown_domain_is_rejected(self):
        response = self.post({"email": self.EMAIL, "link": "https://example.com/"})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(mail.outbox), 0)

    def test_link_without_https_is_rejected(self):
        response = self.post({"email": self.EMAIL, "link": "http://test.dev/report"})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(mail.outbox), 0)

    def test_link_with_lookalike_domain_is_rejected(self):
        response = self.post(
            {"email": self.EMAIL, "link": "https://test.dev.example.com/report"}
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(mail.outbox), 0)

    def test_failed_sending_returns_500(self):
        # Patch only the view's email class: Django's admin error mails, sent
        # when the view logs the failure, must keep working.
        with patch(
            "digitalmeal.education.reports.views.base.EmailMultiAlternatives"
        ) as email_class:
            email_class.return_value.send.side_effect = SMTPException("unreachable")
            response = self.post({"email": self.EMAIL, "link": self.LINK})

        self.assertEqual(response.status_code, 500)
