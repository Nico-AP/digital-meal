from datetime import date

from django.test import TestCase, override_settings

import digitalmeal.education.reports.utils.shared.data as shared_data_utils
import digitalmeal.education.reports.utils.tiktok.data as tiktok_data_utils
import digitalmeal.education.reports.utils.youtube.data as youtube_data_utils


class TestYouTubeVideoTitleExtraction(TestCase):
    def test_get_video_title_dict_skips_entries_without_title(self):
        watch_history = [
            {"titleUrl": "https://www.youtube.com/watch?v=has_title", "title": "A"},
            {"titleUrl": "https://www.youtube.com/watch?v=no_title"},
        ]
        titles = youtube_data_utils.get_video_title_dict(watch_history)
        self.assertEqual(titles, {"has_title": "A"})

    def test_clean_video_title_handles_missing_title(self):
        self.assertIsNone(youtube_data_utils.clean_video_title(None))
        self.assertEqual(
            youtube_data_utils.clean_video_title("Some Title"), "Some Title"
        )


class TestGetEntriesInDateRange(TestCase):
    def test_preserves_original_shape_of_heterogeneous_entries(self):
        entry_with_extra_field = {
            "time": "2025-03-10T12:00:00+00:00",
            "titleUrl": "https://www.youtube.com/watch?v=abc",
        }
        entry_without_extra_field = {"time": "2025-03-10T12:00:00+00:00"}

        result = shared_data_utils.get_entries_in_date_range(
            [entry_with_extra_field, entry_without_extra_field],
            date(2025, 3, 1),
            date(2025, 3, 31),
        )

        self.assertEqual(len(result), 2)
        self.assertNotIn("titleUrl", result[1])
        self.assertEqual(result[0]["titleUrl"], "https://www.youtube.com/watch?v=abc")

    def test_filters_out_of_range_entries(self):
        in_range = {"time": "2025-03-10T12:00:00+00:00"}
        out_of_range = {"time": "2025-01-10T12:00:00+00:00"}

        result = shared_data_utils.get_entries_in_date_range(
            [in_range, out_of_range], date(2025, 3, 1), date(2025, 3, 31)
        )

        self.assertEqual(result, [in_range])

    @override_settings(TIME_ZONE="Europe/Zurich")
    def test_entries_are_assigned_to_their_local_calendar_day(self):
        # 1 March 00:30 in Zurich, but still 28 February in UTC.
        first_day_local = {"time": "2025-02-28T23:30:00+00:00"}
        # 1 April 00:30 in Zurich, but still 31 March in UTC.
        after_last_day_local = {"time": "2025-03-31T22:30:00+00:00"}

        result = shared_data_utils.get_entries_in_date_range(
            [first_day_local, after_last_day_local],
            date(2025, 3, 1),
            date(2025, 3, 31),
        )

        self.assertEqual(result, [first_day_local])

    def test_handles_entries_missing_date_key_entirely(self):
        result = shared_data_utils.get_entries_in_date_range(
            [{"no_date_field": True}], date(2025, 3, 1), date(2025, 3, 31)
        )
        self.assertEqual(result, [])


class TestTikTokAlternateKeyExtraction(TestCase):
    """Tests that watch/search history extraction handles alternative
    field-name variants ("Link"/"link"/"(L|l)ink", "Date"/"date"/"(D|d)ate",
    "searchterm"/"search_term"/"SearchTerm" keys.
    """

    def test_get_video_id_supports_all_link_key_variants(self):
        for key in ["(L|l)ink", "Link", "link"]:
            entry = {key: "https://www.tiktok.com/@/video/1234567890/"}
            self.assertEqual(tiktok_data_utils.get_video_id(entry), "1234567890")

    def test_get_video_id_returns_none_without_link_key(self):
        self.assertIsNone(tiktok_data_utils.get_video_id({}))

    def test_get_watch_date_supports_all_date_key_variants(self):
        for key in ["(D|d)ate", "Date", "date"]:
            entry = {key: "2024-01-01T12:00:00"}
            self.assertEqual(
                tiktok_data_utils.get_watch_date(entry), "2024-01-01T12:00:00"
            )

    def test_extract_watch_history_data_normalizes_alternate_keys(self):
        history = [
            [
                {
                    "Link": "https://www.tiktok.com/@/video/111/",
                    "Date": "2024-01-01T12:00:00",
                },
            ]
        ]
        result = tiktok_data_utils.extract_watch_history_data(history)
        self.assertEqual(result["video_ids"], ["111"])
        self.assertEqual(result["videos"][0]["date"], "2024-01-01T12:00:00")

    def test_extract_search_history_data_supports_all_term_key_variants(self):
        for key in ["SearchTerm", "searchterm", "search_term"]:
            history = [[{key: "cats", "date": "2024-01-01T12:00:00"}]]
            result = tiktok_data_utils.extract_search_history_data(history)
            self.assertEqual(result["search_terms"], ["cats"])

    def test_extract_search_history_data_normalizes_alternate_date_key(self):
        history = [[{"SearchTerm": "cats", "Date": "2024-01-01T12:00:00"}]]
        result = tiktok_data_utils.extract_search_history_data(history)
        self.assertEqual(result["searches"][0]["date"], "2024-01-01T12:00:00")
