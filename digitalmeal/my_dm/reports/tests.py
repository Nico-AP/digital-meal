import datetime as dt
from unittest.mock import MagicMock, patch

import requests
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from digitalmeal.my_dm.reports.utils import get_tiktok_video_metadata
from digitalmeal.my_dm.reports.views.tiktok import BaseStatisticsView
from digitalmeal.my_dm.statistics.models import (
    StatisticsRequest,
    StatisticsScope,
    TikTokWatchHistoryStatistics,
)
from digitalmeal.my_dm.statistics.tests.factories import (
    StatisticsRequestFactory,
    TikTokWatchHistoryStatisticsFactory,
)
from digitalmeal.my_dm.userflow.constants import USERFLOW_SESSION_KEY, URLShortcut
from digitalmeal.shared.tests.factories import UserFactory

METADATA_PATH = "digitalmeal.my_dm.reports.views.tiktok.get_tiktok_video_metadata"
NO_METADATA = {"thumbnail": None, "channel": None}


class TestStatisticsView(TestCase):
    """Tests the request handling of ``BaseStatisticsView`` in the MDM flow."""

    url = reverse("mdm:userflow:reports:tiktok_statistics")
    unavailable_url = reverse("mdm:userflow:reports:report_unavailable")

    def setUp(self):
        # Rendering a ready report would otherwise call TikTok.
        metadata_patcher = patch(METADATA_PATH, return_value=NO_METADATA)
        metadata_patcher.start()
        self.addCleanup(metadata_patcher.stop)
        self.client.force_login(UserFactory())

    def start_userflow(self, statistics_request, *, statistics_requested=True):
        session = self.client.session
        session[USERFLOW_SESSION_KEY] = {
            "statistics_requested": statistics_requested,
            "request_id": str(statistics_request.public_id),
        }
        session.save()

    def test_redirects_to_overview_without_requested_statistics(self):
        self.start_userflow(StatisticsRequestFactory(), statistics_requested=False)

        response = self.client.get(self.url)

        self.assertEqual(response.headers["HX-Redirect"], reverse(URLShortcut.OVERVIEW))

    def test_redirects_to_overview_without_userflow_session(self):
        response = self.client.get(self.url)

        self.assertEqual(response.headers["HX-Redirect"], reverse(URLShortcut.OVERVIEW))

    def test_redirects_to_overview_for_unknown_request(self):
        statistics_request = StatisticsRequestFactory()
        self.start_userflow(statistics_request)
        statistics_request.delete()

        response = self.client.get(self.url)

        self.assertEqual(response.headers["HX-Redirect"], reverse(URLShortcut.OVERVIEW))

    def test_redirects_to_unavailable_when_request_failed(self):
        self.start_userflow(
            StatisticsRequestFactory(status=StatisticsRequest.States.FAILED)
        )

        response = self.client.get(self.url)

        self.assertEqual(response.headers["HX-Redirect"], self.unavailable_url)

    def test_shows_waiting_state_while_request_is_pending(self):
        self.start_userflow(StatisticsRequestFactory())

        response = self.client.get(self.url)

        self.assertNotIn("HX-Redirect", response.headers)
        self.assertFalse(response.context["statistics_ready"])

    def test_redirects_to_unavailable_without_interval_statistics(self):
        stats = TikTokWatchHistoryStatisticsFactory(
            request__status=StatisticsRequest.States.SUCCESS,
            scope=StatisticsScope.FULL,
        )
        self.start_userflow(stats.request)

        response = self.client.get(self.url)

        self.assertEqual(response.headers["HX-Redirect"], self.unavailable_url)

    def test_shows_report_when_interval_statistics_are_ready(self):
        stats = TikTokWatchHistoryStatisticsFactory(
            request__status=StatisticsRequest.States.SUCCESS,
            total_videos=120,
            videos_per_day=4.0,
            avg_session_duration_seconds=45.0,
        )
        self.start_userflow(stats.request)

        response = self.client.get(self.url)

        self.assertNotIn("HX-Redirect", response.headers)
        self.assertTrue(response.context["statistics_ready"])
        self.assertEqual(response.context["videos_total"], 120)

    def test_redirects_to_unavailable_when_rendering_fails(self):
        stats = TikTokWatchHistoryStatisticsFactory(
            request__status=StatisticsRequest.States.SUCCESS
        )
        self.start_userflow(stats.request)

        with patch.object(
            BaseStatisticsView, "_get_peak_day", side_effect=ValueError("broken")
        ):
            response = self.client.get(self.url)

        self.assertEqual(response.headers["HX-Redirect"], self.unavailable_url)

    def test_redirects_to_landing_page_when_logged_out(self):
        self.client.logout()

        response = self.client.get(self.url)

        self.assertRedirects(response, "/", fetch_redirect_response=False)


class TestBaseStatisticsViewSections(SimpleTestCase):
    """Tests how ``BaseStatisticsView`` turns statistics into report sections."""

    def get_view(self, **stats):
        view = BaseStatisticsView()
        view._stats = TikTokWatchHistoryStatistics(**stats)
        return view

    def test_video_counts_default_to_zero_and_hide_section(self):
        stats = self.get_view()._get_video_viewed_stats()

        self.assertEqual(stats["videos_total"], 0)
        self.assertEqual(stats["videos_per_day"], 0)
        self.assertFalse(stats["video_viewed_stats_available"])

    def test_daily_routine_spans_peak_hour(self):
        for peak_hour, expected in [(23, (23, 24)), (24, (0, 1)), (0, (0, 1))]:
            with self.subTest(peak_hour=peak_hour):
                stats = self.get_view(peak_hour=peak_hour)._get_daily_routine_stats()

                self.assertEqual(
                    (stats["routine_start_hour"], stats["routine_end_hour"]), expected
                )
                self.assertTrue(stats["daily_routine_available"])

    def test_daily_routine_is_hidden_without_peak_hour(self):
        stats = self.get_view()._get_daily_routine_stats()

        self.assertIsNone(stats["routine_end_hour"])
        self.assertFalse(stats["daily_routine_available"])

    def test_scrolling_section_is_shown_with_any_threshold(self):
        stats = self.get_view(scroll_threshold_sec=3.0)._get_usage_session_scrolling()

        self.assertTrue(stats["usage_session_scrolling_available"])

    def test_top_video_combines_statistics_with_tiktok_metadata(self):
        view = self.get_view(top_video_id="123", top_video_seen_count=4)

        with patch(
            METADATA_PATH, return_value={"thumbnail": "thumb.jpg", "channel": "max"}
        ) as get_metadata:
            stats = view._get_top_video()

        get_metadata.assert_called_once_with("123")
        self.assertEqual(stats["top_video_thumbnail_url"], "thumb.jpg")
        self.assertEqual(stats["top_video_channel"], "max")
        self.assertEqual(stats["top_video_seen_count"], 4)
        self.assertTrue(stats["top_video_available"])

    def test_peak_day_offers_three_sorted_guesses_with_one_correct(self):
        # The wrong guesses are random, so each count is checked repeatedly.
        for count in (0, 1, 5, 50):
            for _ in range(50):
                with self.subTest(count=count):
                    view = self.get_view(
                        peak_day_date=dt.date(2025, 1, 1), peak_day_video_count=count
                    )

                    guesses = view._get_peak_day()["peak_guesses"]

                    self.assertEqual(len(guesses), 3)
                    self.assertEqual(list(guesses), sorted(guesses))
                    self.assertEqual(
                        [value for value, correct in guesses.items() if correct],
                        [count],
                    )
                    self.assertTrue(all(value >= 0 for value in guesses))

    def test_peak_day_is_hidden_without_statistics(self):
        stats = self.get_view()._get_peak_day()

        self.assertIsNone(stats["peak_guesses"])
        self.assertFalse(stats["peak_day_available"])

    def test_session_duration_is_split_into_hours_minutes_seconds(self):
        stats = self.get_view(
            avg_session_duration_seconds=3725.0
        )._get_usage_session_general()

        self.assertEqual(
            (
                stats["usage_session_hours"],
                stats["usage_session_minutes"],
                stats["usage_session_seconds"],
            ),
            (1, 2, 5),
        )
        self.assertTrue(stats["usage_session_general_available"])

    def test_usage_section_is_hidden_without_session_statistics(self):
        stats = self.get_view()._get_usage_session_general()

        self.assertFalse(stats["usage_session_general_available"])
        self.assertNotIn("usage_img", stats)

    def test_activity_images_are_drawn_from_activity_matrix(self):
        matrix = [[1 if hour == 20 else 0 for hour in range(24)] for _ in range(30)]

        stats = self.get_view(
            date_hour_activity_matrix=matrix
        )._get_usage_session_general()

        for key in (
            "usage_img",
            "usage_img_static",
            "usage_img_highlighted",
            "usage_img_highlighted_static",
        ):
            with self.subTest(key=key):
                self.assertTrue(stats[key].startswith("<svg"))


class TestGetTiktokVideoMetadata(SimpleTestCase):
    def test_returns_thumbnail_and_channel_of_video(self):
        session = MagicMock()
        session.get.return_value.json.return_value = {
            "thumbnail_url": "https://example.com/thumb.jpg",
            "author_name": "max",
        }

        metadata = get_tiktok_video_metadata("123", session=session)

        self.assertEqual(
            metadata, {"thumbnail": "https://example.com/thumb.jpg", "channel": "max"}
        )
        self.assertIn("/video/123/", session.get.call_args.args[0])

    def test_does_not_wait_indefinitely_for_tiktok(self):
        session = MagicMock()

        get_tiktok_video_metadata("123", session=session)

        self.assertIsNotNone(session.get.call_args.kwargs.get("timeout"))

    def test_returns_empty_metadata_when_request_fails(self):
        session = MagicMock()
        session.get.side_effect = requests.ConnectionError()

        metadata = get_tiktok_video_metadata("123", session=session)

        self.assertEqual(metadata, {"thumbnail": None, "channel": None})
