from datetime import UTC, date, datetime, timedelta

from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

import digitalmeal.education.reports.utils.youtube.example_data as youtube_data
import digitalmeal.education.reports.views.youtube as youtube_views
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
VIDEO_URL = "https://www.youtube.com/watch?v="

WATCH_HISTORY_SECTION_TEMPLATES = [
    "reports/components/watch_history_stats_section.html",
    "reports/components/watch_history_timeseries_section.html",
    "reports/components/watch_history_daily_heatmap_section.html",
    "reports/components/watch_history_fav_video_section.html",
]


class YouTubeSectionsTestCase(TestCase):
    """Shared test base for class and individual section view tests: a YouTube
    classroom whose project has the watch history, search history and
    subscription blueprints, plus synthetic data to donate.
    """

    @classmethod
    def setUpTestData(cls):
        cls.user = UserFactory()
        project = DonationProjectFactory(owner__user=cls.user)
        uploader = FileUploaderFactory(project=project)
        cls.watched_videos_bp = DonationBlueprintFactory(
            project=project, file_uploader=uploader, name="Angesehene Videos"
        )
        cls.searches_bp = DonationBlueprintFactory(
            project=project, file_uploader=uploader, name="Suchverlauf"
        )
        cls.subscriptions_bp = DonationBlueprintFactory(
            project=project, file_uploader=uploader, name="Abonnierte Kanäle"
        )
        cls.classroom = ClassroomFactory(
            owner=cls.user,
            base_module__ddm_project=project,
            base_module__report_prefix="youtube",
        )
        cls.watch_history_data = youtube_data.generate_synthetic_watch_history(
            datetime.now(), 10
        )
        cls.search_data = youtube_data.generate_synthetic_search_history(
            datetime.now(), 10
        )
        cls.subscription_data = [
            {
                "Channel ID|Kanal-ID|ID des cha.*|ID canale": channel_id,
                "Channel title|Kanaltitel|Titres des cha.*|Titolo canale": title,
            }
            for channel_id, title in [
                ("UC1yNl2E10ZzKApQdRuTQ6tw", "Kanal A"),
                ("CC1yNl2E10ZzKApQdRuTQ6tw", "Kanal B"),
            ]
        ]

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


class TestYouTubeExampleReport(TestCase):
    def test_page_renders(self):
        response = self.client.get(reverse("youtube_example_report"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "reports/youtube/example_report.html")


class TestWatchHistorySectionsMixin(SimpleTestCase):
    def test_overall_statistics_count_all_and_unique_videos(self):
        watch_dates = [
            datetime(2025, 3, 1, 12, tzinfo=UTC),
            datetime(2025, 3, 3, 12, tzinfo=UTC),
            datetime(2025, 3, 5, 12, tzinfo=UTC),
            datetime(2025, 3, 5, 13, tzinfo=UTC),
        ]
        watch_history = [{"time": watch_date.isoformat()} for watch_date in watch_dates]

        stats = youtube_views.WatchHistorySectionsMixin.get_overall_statistics(
            watch_history, ["a", "a", "b", "b"], watch_dates, n_donations=2
        )

        self.assertEqual(stats["n_videos"], 4)
        self.assertEqual(stats["n_videos_unique"], 2)
        self.assertEqual(stats["n_videos_mean"], 2)
        self.assertEqual(stats["n_videos_per_day"], 1)

    def test_overall_statistics_for_watch_history_within_one_day(self):
        now = timezone.now()
        watch_dates = [now - timedelta(hours=5), now - timedelta(hours=1), now]
        watch_history = [{"time": watch_date.isoformat()} for watch_date in watch_dates]

        stats = youtube_views.WatchHistorySectionsMixin.get_overall_statistics(
            watch_history, ["a", "b", "c"], watch_dates
        )

        self.assertEqual(stats["n_videos_per_day"], 3)

    def test_interval_of_whole_month_counts_all_its_days(self):
        watch_history = [
            {"time": datetime(2025, 3, day, 12, tzinfo=UTC).isoformat()}
            for day in range(1, 32)
        ]

        stats = youtube_views.WatchHistorySectionsMixin.get_interval_statistics(
            watch_history, (date(2025, 3, 1), date(2025, 3, 31))
        )

        self.assertEqual(stats["n_videos_per_interval"], 1)

    def test_interval_of_a_single_day_counts_as_one_day(self):
        watch_history = [
            {"time": "2025-03-10T08:00:00+00:00"},
            {"time": "2025-03-10T09:00:00+00:00"},
        ]

        stats = youtube_views.WatchHistorySectionsMixin.get_interval_statistics(
            watch_history, (date(2025, 3, 10), date(2025, 3, 10))
        )

        self.assertEqual(stats["n_videos_per_interval"], 2)

    def test_interval_statistics_count_only_videos_in_interval(self):
        watch_history = [
            {"titleUrl": VIDEO_URL + "a", "time": "2025-02-20T12:00:00+00:00"},
            {"titleUrl": VIDEO_URL + "a", "time": "2025-03-10T12:00:00+00:00"},
            {"titleUrl": VIDEO_URL + "b", "time": "2025-03-20T12:00:00+00:00"},
            {"titleUrl": VIDEO_URL + "b", "time": "2025-03-21T12:00:00+00:00"},
        ]

        stats = youtube_views.WatchHistorySectionsMixin.get_interval_statistics(
            watch_history, (date(2025, 3, 1), date(2025, 3, 30)), n_donations=2
        )

        self.assertEqual(stats["n_videos"], 3)
        self.assertEqual(stats["n_videos_unique"], 2)
        self.assertEqual(stats["n_videos_mean"], 1.5)
        self.assertEqual(stats["n_videos_per_interval"], 0.1)

    def test_favorite_videos_are_ranked_by_watch_count_with_clean_titles(self):
        video_ids = ["a", "b", "b", "c", "c", "c"]
        watch_history = [
            {"titleUrl": VIDEO_URL + video_id, "title": f"Watched Video {video_id}"}
            for video_id in video_ids
        ]

        favorites = youtube_views.WatchHistorySectionsMixin.get_favorite_videos(
            watch_history, video_ids, top_n=2
        )

        self.assertEqual(
            [(video["id"], video["count"], video["title"]) for video in favorites],
            [("c", 3, "Video c"), ("b", 2, "Video b")],
        )


class TestWatchHistorySectionsClassMixin(SimpleTestCase):
    def test_most_watched_channels_exclude_channels_of_a_single_participant(self):
        channels = (
            youtube_views.WatchHistorySectionsClassMixin.get_most_watched_channels(
                [["A", "A", "B"], ["A"]]
            )
        )

        self.assertEqual(channels["channel_list_top_10"].to_dict(), {"A": 3})
        self.assertEqual(channels["n_unique"], 2)
        self.assertEqual(channels["n_multiple"], 1)
        self.assertEqual(channels["share_multiple"], 0.5)

    def test_channel_repeated_by_one_participant_counts_as_one_viewer(self):
        channels = (
            youtube_views.WatchHistorySectionsClassMixin.get_most_watched_channels(
                [["B", "B"], ["A"]]
            )
        )

        self.assertEqual(channels["channel_list_top_10"].to_dict(), {})
        self.assertEqual(channels["n_multiple"], 0)

    def test_most_watched_channels_are_limited_to_ten(self):
        shared_channels = [f"channel-{i}" for i in range(11)]

        channels = (
            youtube_views.WatchHistorySectionsClassMixin.get_most_watched_channels(
                [shared_channels, shared_channels]
            )
        )

        self.assertEqual(len(channels["channel_list_top_10"]), 10)


class TestWatchHistorySectionsClass(YouTubeSectionsTestCase):
    def setUp(self):
        self.client.force_login(self.user)
        self.url = reverse(
            "youtube_class_report_wh_sections",
            kwargs={"url_id": self.classroom.url_id},
        )

    def test_sections_render_with_five_donations(self):
        for _ in range(5):
            self.create_participant_with_donation(
                self.watched_videos_bp, self.watch_history_data["data"]
            )

        response = self.client.get(self.url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/youtube/_watch_history_report_class.html"
        )
        self.assertTemplateUsed(
            response, "reports/components/watch_history_fav_channels_section_class.html"
        )
        for template in WATCH_HISTORY_SECTION_TEMPLATES:
            self.assertTemplateUsed(response, template)

    def test_sections_render_with_mixed_timezone_watch_history(self):
        now = timezone.now()
        naive_entry = {
            "title": "Watched a video",
            "titleUrl": "https://www.youtube.com/watch?v=naive12345",
            "time": (now - timedelta(days=2)).replace(tzinfo=None).isoformat(),
        }
        aware_entry = {
            "title": "Watched another video",
            "titleUrl": "https://www.youtube.com/watch?v=aware67890",
            "time": (now - timedelta(days=1)).isoformat(),
        }
        for i in range(5):
            entry = naive_entry if i % 2 == 0 else aware_entry
            self.create_participant_with_donation(self.watched_videos_bp, [entry])

        response = self.client.get(self.url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/components/watch_history_stats_section.html"
        )

    def test_interval_statistics_include_entries_without_title_url(self):
        # The reference interval is the month before the first donation (now).
        within_reference_interval = timezone.now().replace(day=1) - timedelta(days=5)
        entry_with_url = {
            "title": "Watched a video",
            "titleUrl": "https://www.youtube.com/watch?v=abc123",
            "time": within_reference_interval.isoformat(),
        }
        entry_without_url = {
            "title": "A video that has been removed",
            "time": within_reference_interval.isoformat(),
        }
        for i in range(5):
            entry = entry_with_url if i % 2 == 0 else entry_without_url
            self.create_participant_with_donation(self.watched_videos_bp, [entry])

        response = self.client.get(self.url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["stats_interval"]["n_videos"], 5)


class TestWatchHistorySectionsIndividual(YouTubeSectionsTestCase):
    def test_sections_render_for_participant_with_donation(self):
        participant = self.create_participant_with_donation(
            self.watched_videos_bp,
            self.watch_history_data["data"],
            end_time=timezone.now(),
        )
        url = self.get_individual_url(
            "youtube_individual_report_wh_sections", participant
        )

        response = self.client.get(url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/youtube/_watch_history_report_individual.html"
        )
        self.assertTemplateUsed(
            response,
            "reports/components/watch_history_fav_channels_section_individual.html",
        )
        for template in WATCH_HISTORY_SECTION_TEMPLATES:
            self.assertTemplateUsed(response, template)

    def test_sections_are_unavailable_without_watch_dates(self):
        participant = self.create_participant_with_donation(
            self.watched_videos_bp,
            [{"title": "Watched Video a", "titleUrl": VIDEO_URL + "a"}],
            end_time=timezone.now(),
        )
        url = self.get_individual_url(
            "youtube_individual_report_wh_sections", participant
        )

        response = self.client.get(url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["wh_available"])
        self.assertTemplateNotUsed(
            response, "reports/components/watch_history_stats_section.html"
        )


class TestWatchHistorySectionsExample(TestCase):
    def test_sections_render_with_synthetic_data(self):
        response = self.client.get(
            reverse("youtube_example_report_wh_sections"), **HTMX_HEADERS
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/youtube/_watch_history_report_individual.html"
        )
        self.assertTrue(response.context["wh_available"])


class TestSearchHistorySectionsMixin(SimpleTestCase):
    def test_search_history_statistics_count_overall_and_interval(self):
        search_history = [
            {"time": "2025-02-20T12:00:00+00:00"},
            {"time": "2025-03-10T12:00:00+00:00"},
            {"time": "2025-03-20T12:00:00+00:00"},
        ]

        stats = youtube_views.SearchHistorySectionsMixin.get_search_history_statistics(
            search_history, (date(2025, 3, 1), date(2025, 3, 31)), n_donations=2
        )

        self.assertEqual(stats["n_searches"], 3)
        self.assertEqual(stats["n_searches_mean"], 1.5)
        self.assertEqual(stats["n_searches_interval"], 2)
        self.assertEqual(stats["n_searches_mean_interval"], 1)


class TestSearchHistorySectionsClass(YouTubeSectionsTestCase):
    def test_sections_render_with_five_donations(self):
        for _ in range(5):
            self.create_participant_with_donation(
                self.searches_bp, self.search_data["data"]
            )
        self.client.force_login(self.user)
        url = reverse(
            "youtube_class_report_sh_sections",
            kwargs={"url_id": self.classroom.url_id},
        )

        response = self.client.get(url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/youtube/_search_history_report_class.html"
        )
        self.assertTemplateUsed(
            response, "reports/components/search_history_wordcloud.html"
        )


class TestSearchHistorySectionsIndividual(YouTubeSectionsTestCase):
    def test_sections_render_for_participant_with_donation(self):
        participant = self.create_participant_with_donation(
            self.searches_bp, self.search_data["data"], end_time=timezone.now()
        )
        url = self.get_individual_url(
            "youtube_individual_report_sh_sections", participant
        )

        response = self.client.get(url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/youtube/_search_history_report_individual.html"
        )
        self.assertTemplateUsed(
            response, "reports/components/search_history_wordcloud.html"
        )

    def test_sections_are_unavailable_without_search_terms(self):
        participant = self.create_participant_with_donation(
            self.searches_bp,
            [{"time": timezone.now().isoformat()}],
            end_time=timezone.now(),
        )
        url = self.get_individual_url(
            "youtube_individual_report_sh_sections", participant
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
            reverse("youtube_example_report_sh_sections"), **HTMX_HEADERS
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/youtube/_search_history_report_individual.html"
        )
        self.assertTrue(response.context["sh_available"])


class TestSubscriptionSectionMixin(SimpleTestCase):
    def test_subscription_data_counts_channels_of_several_participants(self):
        mixin = youtube_views.SubscriptionSectionMixin()
        mixin.sub_data = [
            [{"channel_title": "A"}, {"channel_title": "B"}],
            [{"channel_title": "A"}, {"channel_title": "C"}],
        ]

        sub_data = mixin.get_sub_data()

        self.assertEqual(sub_data["n_distinct"], 3)
        self.assertEqual(sub_data["n_more_than_one"], 2)


class TestSubscriptionSectionsClass(YouTubeSectionsTestCase):
    def setUp(self):
        self.client.force_login(self.user)
        self.url = reverse(
            "youtube_class_report_sub_sections",
            kwargs={"url_id": self.classroom.url_id},
        )

    def test_section_is_unavailable_with_fewer_than_five_donations(self):
        for _ in range(4):
            self.create_participant_with_donation(
                self.subscriptions_bp, self.subscription_data
            )

        response = self.client.get(self.url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["subs_available"])

    def test_sections_render_with_five_donations(self):
        for _ in range(5):
            self.create_participant_with_donation(
                self.subscriptions_bp, self.subscription_data
            )

        response = self.client.get(self.url, **HTMX_HEADERS)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "reports/youtube/_subscriptions_report_class.html"
        )
        self.assertTemplateUsed(
            response, "reports/components/subscribed_channels_section.html"
        )
        self.assertEqual(response.context["n_distinct"], 2)
