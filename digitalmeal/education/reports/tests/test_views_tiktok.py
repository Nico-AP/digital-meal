from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

import digitalmeal.education.reports.utils.tiktok.data as tiktok_data_utils
import digitalmeal.education.reports.utils.tiktok.example_data as tiktok_data
import digitalmeal.education.reports.views.tiktok as tiktok_views
from digitalmeal.education.tool.tests.factories import (
    ClassroomFactory,
    ClassroomParticipantFactory,
)
from digitalmeal.shared.tests.factories import (
    DataDonationFactory,
    DonationBlueprintFactory,
    DonationProjectFactory,
    FileUploaderFactory,
    UserFactory,
)

HTMX_HEADERS = {"HTTP_HX-Request": "true"}

WATCH_HISTORY_SECTION_TEMPLATES = [
    "reports/components/watch_history_stats_section.html",
    "reports/components/watch_history_timeseries_section.html",
    "reports/components/watch_history_daily_heatmap_section.html",
    "reports/components/watch_history_fav_video_section.html",
]


class MockVideoMetadataMixin:
    """Replaces calls to TikTok's oEmbed API and the rate-limit pause between
    them.
    """

    FAKE_THUMBNAIL = "https://example.com/fake-thumbnail.jpg"
    FAKE_CHANNEL = "fake-channel"

    def setUp(self):
        super().setUp()
        metadata_patcher = patch(
            "digitalmeal.education.reports.views.tiktok.get_video_metadata",
            return_value={
                "thumbnail": self.FAKE_THUMBNAIL,
                "channel": self.FAKE_CHANNEL,
            },
        )
        self.mock_get_video_metadata = metadata_patcher.start()
        self.addCleanup(metadata_patcher.stop)

        sleep_patcher = patch("digitalmeal.education.reports.views.tiktok.time.sleep")
        sleep_patcher.start()
        self.addCleanup(sleep_patcher.stop)


class TikTokSectionsTestCase(MockVideoMetadataMixin, TestCase):
    """Shared test base for class and individual section view tests: a TikTok
    classroom whose project has the primary watch and search history
    blueprints, plus synthetic data to donate.
    """

    @classmethod
    def setUpTestData(cls):
        cls.user = UserFactory()
        cls.project = DonationProjectFactory(owner__user=cls.user)
        cls.uploader = FileUploaderFactory(project=cls.project)
        cls.watched_videos_bp = DonationBlueprintFactory(
            project=cls.project, file_uploader=cls.uploader, name="Angesehene Videos"
        )
        cls.searches_bp = DonationBlueprintFactory(
            project=cls.project, file_uploader=cls.uploader, name="Durchgeführte Suchen"
        )
        cls.classroom = ClassroomFactory(
            owner=cls.user,
            base_module__ddm_project=cls.project,
            base_module__report_prefix="tiktok",
        )
        cls.watch_history_data = tiktok_data.generate_synthetic_watch_history(
            datetime.now(), 10
        )
        cls.search_data = tiktok_data.generate_synthetic_search_history(
            datetime.now(), 10
        )

    def create_participant_with_donation(self, blueprint, data, **participant_kwargs):
        participant = ClassroomParticipantFactory(
            classroom=self.classroom, **participant_kwargs
        )
        DataDonationFactory(participant=participant, blueprint=blueprint, data=data)
        return participant

    def get_individual_url(self, url_name, participant):
        return reverse(
            url_name,
            kwargs={
                "url_id": self.classroom.url_id,
                "participant_id": participant.external_id,
            },
        )


class TestTikTokClassReport(TikTokSectionsTestCase):
    def test_page_renders_for_owner(self):
        self.client.force_login(self.user)
        url = reverse("tiktok_class_report", kwargs={"url_id": self.classroom.url_id})

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "reports/tiktok/class_report.html")


class TestTikTokIndividualReport(TikTokSectionsTestCase):
    def test_page_renders_for_participant(self):
        participant = self.create_participant_with_donation(
            self.watched_videos_bp,
            self.watch_history_data["data"],
            end_time=timezone.now(),
        )
        url = self.get_individual_url("tiktok_individual_report", participant)

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "reports/tiktok/individual_report.html")


class TestTikTokExampleReport(TestCase):
    def test_page_renders(self):
        response = self.client.get(reverse("tiktok_example_report"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "reports/tiktok/example_report.html")


class TestWatchHistorySectionsMixin(MockVideoMetadataMixin, SimpleTestCase):
    def test_interval_statistics_count_only_videos_in_interval(self):
        watch_history = [
            {"id": "a", "date": "2025-02-20T12:00:00+00:00"},
            {"id": "a", "date": "2025-03-10T12:00:00+00:00"},
            {"id": "b", "date": "2025-03-20T12:00:00+00:00"},
            {"id": "b", "date": "2025-03-21T12:00:00+00:00"},
        ]

        stats = tiktok_views.WatchHistorySectionsMixin.get_interval_statistics(
            watch_history, (date(2025, 3, 1), date(2025, 3, 30)), n_donations=2
        )

        self.assertEqual(stats["n_videos"], 3)
        self.assertEqual(stats["n_videos_unique"], 2)
        self.assertEqual(stats["n_videos_mean"], 1.5)
        self.assertEqual(stats["n_videos_per_interval"], 0.1)

    @override_settings(TIME_ZONE="Europe/Zurich")
    def test_interval_statistics_include_whole_first_and_last_day_in_local_time(self):
        watch_history = [
            # 1 March 00:30 and 31 March 23:30 in Zurich.
            {"id": "a", "date": "2025-02-28T23:30:00+00:00"},
            {"id": "b", "date": "2025-03-31T21:30:00+00:00"},
            # 1 April 00:30 in Zurich.
            {"id": "c", "date": "2025-03-31T22:30:00+00:00"},
        ]

        stats = tiktok_views.WatchHistorySectionsMixin.get_interval_statistics(
            watch_history, (date(2025, 3, 1), date(2025, 3, 31))
        )

        self.assertEqual(stats["n_videos"], 2)

    def test_interval_of_whole_month_counts_all_its_days(self):
        watch_history = [
            {"id": str(day), "date": datetime(2025, 3, day, 12, tzinfo=UTC).isoformat()}
            for day in range(1, 32)
        ]

        stats = tiktok_views.WatchHistorySectionsMixin.get_interval_statistics(
            watch_history, (date(2025, 3, 1), date(2025, 3, 31))
        )

        self.assertEqual(stats["n_videos_per_interval"], 1)

    def test_interval_of_a_single_day_counts_as_one_day(self):
        watch_history = [
            {"id": "a", "date": "2025-03-10T08:00:00+00:00"},
            {"id": "b", "date": "2025-03-10T09:00:00+00:00"},
        ]

        stats = tiktok_views.WatchHistorySectionsMixin.get_interval_statistics(
            watch_history, (date(2025, 3, 10), date(2025, 3, 10))
        )

        self.assertEqual(stats["n_videos_per_interval"], 2)

    def test_favorite_videos_are_ranked_by_watch_count(self):
        video_ids = ["a", "b", "b", "c", "c", "c"]

        favorites = tiktok_views.WatchHistorySectionsMixin.get_favorite_videos(
            video_ids, top_n=2
        )

        self.assertEqual(
            [(video["id"], video["count"]) for video in favorites],
            [("c", 3), ("b", 2)],
        )
        self.assertEqual(favorites[0]["thumbnail"], self.FAKE_THUMBNAIL)
        self.assertEqual(favorites[0]["channel"], self.FAKE_CHANNEL)

    def test_overall_statistics_for_watch_history_within_one_day(self):
        now = timezone.now()
        watch_dates = [now - timedelta(hours=5), now - timedelta(hours=1), now]

        stats = tiktok_views.WatchHistorySectionsMixin.get_overall_statistics(
            ["a", "b", "c"], watch_dates
        )

        self.assertEqual(stats["n_videos_per_day"], 3)

    def test_overall_statistics_for_mixed_timezone_watch_history(self):
        now = timezone.now()
        history = [
            [
                {
                    "Link": "https://www.tiktok.com/@/video/1/",
                    "Date": now.isoformat(),
                },
                {
                    "Link": "https://www.tiktok.com/@/video/2/",
                    "Date": (now - timedelta(days=1)).replace(tzinfo=None).isoformat(),
                },
            ]
        ]
        wh_data = tiktok_data_utils.extract_watch_history_data(history)
        self.assertEqual(len(wh_data["video_dates"]), 2)

        stats = tiktok_views.WatchHistorySectionsMixin.get_overall_statistics(
            wh_data["video_ids"], wh_data["video_dates"], n_donations=1
        )
        self.assertEqual(stats["n_videos"], 2)


class TestWatchHistorySectionsClass(TikTokSectionsTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)
        self.url = reverse(
            "tiktok_class_report_wh_sections",
            kwargs={"url_id": self.classroom.url_id},
        )

    def test_sections_render_with_five_donations(self):
        for _ in range(5):
            self.create_participant_with_donation(
                self.watched_videos_bp, self.watch_history_data["data"]
            )

        response = self.client.get(self.url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.FAKE_THUMBNAIL)
        self.assertContains(response, self.FAKE_CHANNEL)
        self.assertTemplateUsed(
            response, "reports/tiktok/_watch_history_report_class.html"
        )
        for template in WATCH_HISTORY_SECTION_TEMPLATES:
            self.assertTemplateUsed(response, template)

    def test_sections_render_with_mixed_timezone_watch_history(self):
        now = timezone.now()
        naive_entry = {
            "(D|d)ate": (now - timedelta(days=2)).replace(tzinfo=None).isoformat(),
            "(L|l)ink": "https://www.tiktok.com/@/video/naive/",
        }
        aware_entry = {
            "(D|d)ate": (now - timedelta(days=1)).isoformat(),
            "(L|l)ink": "https://www.tiktok.com/@/video/aware/",
        }
        for i in range(5):
            entry = naive_entry if i % 2 == 0 else aware_entry
            self.create_participant_with_donation(self.watched_videos_bp, [entry])

        response = self.client.get(self.url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/components/watch_history_stats_section.html"
        )

    def test_sections_render_when_min_donations_are_spread_across_blueprint_names(self):
        alt_watched_videos_bp = DonationBlueprintFactory(
            project=self.project, file_uploader=self.uploader, name="watched_videos"
        )
        blueprints = [self.watched_videos_bp] * 3 + [alt_watched_videos_bp] * 2
        for blueprint in blueprints:
            self.create_participant_with_donation(
                blueprint, self.watch_history_data["data"]
            )

        response = self.client.get(self.url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/components/watch_history_stats_section.html"
        )
        self.assertEqual(response.context["n_participants"], 5)


class TestWatchHistorySectionsIndividual(TikTokSectionsTestCase):
    def test_sections_render_for_participant_with_donation(self):
        participant = self.create_participant_with_donation(
            self.watched_videos_bp,
            self.watch_history_data["data"],
            end_time=timezone.now(),
        )
        url = self.get_individual_url(
            "tiktok_individual_report_wh_sections", participant
        )

        response = self.client.get(url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.mock_get_video_metadata.assert_called()
        self.assertContains(response, self.FAKE_THUMBNAIL)
        self.assertContains(response, self.FAKE_CHANNEL)
        self.assertTemplateUsed(
            response, "reports/tiktok/_watch_history_report_individual.html"
        )
        for template in WATCH_HISTORY_SECTION_TEMPLATES:
            self.assertTemplateUsed(response, template)

    def test_sections_render_for_data_under_alternate_blueprint_name(self):
        """Data donated under an alternate blueprint name (e.g. because the
        DDP export used a different file name than "Angesehene Videos")
        is picked up by the get_wh_data fallback.
        """
        alt_watched_videos_bp = DonationBlueprintFactory(
            project=self.project, file_uploader=self.uploader, name="watched_videos"
        )
        participant = self.create_participant_with_donation(
            alt_watched_videos_bp,
            self.watch_history_data["data"],
            end_time=timezone.now(),
        )
        url = self.get_individual_url(
            "tiktok_individual_report_wh_sections", participant
        )

        response = self.client.get(url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/components/watch_history_stats_section.html"
        )

    def test_sections_are_unavailable_without_valid_videos(self):
        participant = self.create_participant_with_donation(
            self.watched_videos_bp,
            [{"(D|d)ate": timezone.now().isoformat()}],
            end_time=timezone.now(),
        )
        url = self.get_individual_url(
            "tiktok_individual_report_wh_sections", participant
        )

        response = self.client.get(url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["wh_available"])
        self.assertTemplateNotUsed(
            response, "reports/components/watch_history_stats_section.html"
        )


class TestWatchHistorySectionsExample(MockVideoMetadataMixin, TestCase):
    def test_sections_render_with_synthetic_data(self):
        response = self.client.get(
            reverse("tiktok_example_report_wh_sections"), **HTMX_HEADERS
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/tiktok/_watch_history_report_individual.html"
        )
        self.assertTrue(response.context["wh_available"])


class TestSearchHistorySectionsMixin(SimpleTestCase):
    def test_search_history_interval_statistics_finds_alternate_date_key(self):
        history = [[{"searchterm": "cats", "date": "2025-03-10T12:00:00+00:00"}]]
        sh_data = tiktok_data_utils.extract_search_history_data(history)

        stats = tiktok_views.SearchHistorySectionsMixin.get_search_history_statistics(
            sh_data["searches"],
            (date(2025, 3, 1), date(2025, 3, 31)),
            n_donations=1,
        )
        self.assertEqual(stats["n_searches_interval"], 1)


class TestSearchHistorySectionsClass(TikTokSectionsTestCase):
    def test_sections_render_with_five_donations(self):
        for _ in range(5):
            self.create_participant_with_donation(
                self.searches_bp, self.search_data["data"]
            )
        self.client.force_login(self.user)
        url = reverse(
            "tiktok_class_report_sh_sections",
            kwargs={"url_id": self.classroom.url_id},
        )

        response = self.client.get(url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/tiktok/_search_history_report_class.html"
        )
        self.assertTemplateUsed(
            response, "reports/components/search_history_wordcloud.html"
        )

    def test_statistics_use_donations_spread_across_blueprint_names(self):
        alt_searches_bp = DonationBlueprintFactory(
            project=self.project, file_uploader=self.uploader, name="searches"
        )
        for blueprint in [self.searches_bp] * 3 + [alt_searches_bp] * 2:
            self.create_participant_with_donation(blueprint, self.search_data["data"])
        self.client.force_login(self.user)
        url = reverse(
            "tiktok_class_report_sh_sections",
            kwargs={"url_id": self.classroom.url_id},
        )

        response = self.client.get(url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["view"].sh_data["n_participants"], 5)


class TestSearchHistorySectionsIndividual(TikTokSectionsTestCase):
    def test_sections_render_for_participant_with_donation(self):
        participant = self.create_participant_with_donation(
            self.searches_bp, self.search_data["data"], end_time=timezone.now()
        )
        url = self.get_individual_url(
            "tiktok_individual_report_sh_sections", participant
        )

        response = self.client.get(url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/tiktok/_search_history_report_individual.html"
        )
        self.assertTemplateUsed(
            response, "reports/components/search_history_wordcloud.html"
        )

    def test_sections_render_for_data_under_alternate_blueprint_name(self):
        """Data donated under an alternate blueprint name (e.g. because the
        DDP export used a different file name than "Durchgeführte Suchen")
        is picked up by the get_search_data fallback.
        """
        alt_searches_bp = DonationBlueprintFactory(
            project=self.project, file_uploader=self.uploader, name="searches"
        )
        participant = self.create_participant_with_donation(
            alt_searches_bp,
            self.search_data["data"],
            end_time=timezone.now(),
        )
        url = self.get_individual_url(
            "tiktok_individual_report_sh_sections", participant
        )

        response = self.client.get(url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/components/search_history_wordcloud.html"
        )

    def test_sections_are_unavailable_without_search_terms(self):
        participant = self.create_participant_with_donation(
            self.searches_bp,
            [{"date": timezone.now().isoformat()}],
            end_time=timezone.now(),
        )
        url = self.get_individual_url(
            "tiktok_individual_report_sh_sections", participant
        )

        response = self.client.get(url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["sh_available"])
        self.assertTemplateNotUsed(
            response, "reports/components/search_history_wordcloud.html"
        )


class TestSearchHistorySectionsExample(TestCase):
    def test_sections_render_with_synthetic_data(self):
        response = self.client.get(
            reverse("tiktok_example_report_sh_sections"), **HTMX_HEADERS
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/tiktok/_search_history_report_individual.html"
        )
        self.assertTrue(response.context["sh_available"])
