from unittest.mock import patch

from django.conf import settings
from django.db import connection
from django.test import TestCase

from digitalmeal.my_dm.datadonation.utils import get_tiktok_wh_data
from digitalmeal.my_dm.statistics.models import (
    StatisticsRequest,
    StatisticsScope,
    TikTokWatchHistoryStatistics,
)
from digitalmeal.my_dm.statistics.services.tiktok_statistics import (
    WatchHistoryStatisticsGenerator,
)
from digitalmeal.my_dm.statistics.tasks import (
    compute_tiktok_wh_statistics_from_donation,
)
from digitalmeal.my_dm.statistics.tests.factories import StatisticsRequestFactory
from digitalmeal.shared.tests.factories import DataDonationFactory, ParticipantFactory

WATCH_HISTORY = [
    {"Date": "2024-01-15 10:00:00", "Link": "video123"},
    {"Date": "2024-01-15 10:05:00", "Link": "video456"},
    {"Date": "2024-01-16 14:00:00", "Link": "video789"},
]
GENERATOR_PATH = "digitalmeal.my_dm.statistics.tasks.WatchHistoryStatisticsGenerator"


def _corrupt_public_id(pk: int) -> None:
    """Writes a non-UUID string directly into `public_id` via raw SQL.

    Django's UUIDField coerces/validates the value on every ORM write path
    (`.create()`, `.save()`, even `.update()`), so there is no way to
    reproduce the corrupted value observed in production through the ORM -
    whatever wrote it there must have gone around Django entirely (raw SQL,
    a data import/restore, etc.). Raw SQL is therefore also the only way to
    simulate it here.
    """
    table = StatisticsRequest._meta.db_table
    with connection.cursor() as cursor:
        cursor.execute(
            f"UPDATE {table} SET public_id = %s WHERE id = %s",  # noqa: S608
            ["not-a-valid-uuid", pk],
        )


class TestComputeTiktokWhStatisticsFromDonation(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.participant = ParticipantFactory()
        DataDonationFactory(
            participant=cls.participant,
            blueprint__name=settings.MDM_DDM_TIKTOK_WH_BP_NAME,
            data=WATCH_HISTORY,
        )

    def create_request(self):
        return StatisticsRequestFactory(
            participant=self.participant, status=StatisticsRequest.States.PENDING
        )

    def run_task(self, statistics_request):
        """Run the task eagerly, as a worker would, including its retries."""
        return compute_tiktok_wh_statistics_from_donation.apply(
            kwargs={
                "statistics_scope": StatisticsScope.FULL,
                "statistics_request_id": statistics_request.pk,
                "ddm_project_id": self.participant.project.pk,
            }
        )

    def test_statistics_are_saved_and_request_succeeds(self):
        statistics_request = self.create_request()

        result = self.run_task(statistics_request).get()

        stats = TikTokWatchHistoryStatistics.objects.get(request=statistics_request)
        self.assertEqual(stats.scope, StatisticsScope.FULL)
        self.assertEqual(result["stats_id"], str(stats.public_id))
        statistics_request.refresh_from_db()
        self.assertEqual(statistics_request.status, StatisticsRequest.States.SUCCESS)

    def test_request_fails_without_watch_history(self):
        statistics_request = StatisticsRequestFactory(
            participant=ParticipantFactory(project=self.participant.project)
        )

        result = self.run_task(statistics_request).get()

        self.assertIsNone(result["stats_id"])
        statistics_request.refresh_from_db()
        self.assertEqual(statistics_request.status, StatisticsRequest.States.FAILED)
        self.assertFalse(TikTokWatchHistoryStatistics.objects.exists())

    def test_request_fails_at_once_when_project_is_missing(self):
        statistics_request = self.create_request()

        with patch(
            "digitalmeal.my_dm.statistics.tasks.get_tiktok_wh_data",
            wraps=get_tiktok_wh_data,
        ) as load_data:
            compute_tiktok_wh_statistics_from_donation.apply(
                kwargs={
                    "statistics_request_id": statistics_request.pk,
                    "ddm_project_id": 0,
                }
            )

        load_data.assert_called_once()  # no retries
        statistics_request.refresh_from_db()
        self.assertEqual(statistics_request.status, StatisticsRequest.States.FAILED)

    def test_unknown_request_is_skipped(self):
        result = compute_tiktok_wh_statistics_from_donation(statistics_request_id=0)

        self.assertIsNone(result)

    def test_failed_computation_is_retried_and_can_succeed(self):
        statistics_request = self.create_request()
        real_generator = WatchHistoryStatisticsGenerator
        attempts = [ValueError("temporary"), None]

        def flaky_generator(*args, **kwargs):
            error = attempts.pop(0)
            if error:
                raise error
            return real_generator(*args, **kwargs)

        with patch(GENERATOR_PATH, side_effect=flaky_generator):
            self.run_task(statistics_request)

        statistics_request.refresh_from_db()
        self.assertEqual(statistics_request.status, StatisticsRequest.States.SUCCESS)
        self.assertTrue(
            TikTokWatchHistoryStatistics.objects.filter(
                request=statistics_request
            ).exists()
        )

    def test_request_fails_after_last_retry(self):
        statistics_request = self.create_request()

        with patch(GENERATOR_PATH, side_effect=ValueError("permanent")) as generator:
            result = self.run_task(statistics_request)

        self.assertEqual(generator.call_count, 4)  # first attempt and 3 retries
        self.assertIsInstance(result.result, ValueError)
        statistics_request.refresh_from_db()
        self.assertEqual(statistics_request.status, StatisticsRequest.States.FAILED)

    @patch("digitalmeal.my_dm.statistics.tasks.get_tiktok_wh_data")
    def test_does_not_crash_on_corrupted_public_id(self, mock_get_data):
        """Regression test for a production incident.

        A corrupted ``public_id`` on a ``StatisticsRequest`` row crashed this task
        with an unhandled ``ValueError`` ("badly formed hexadecimal UUID string")
        the moment the row was fetched, before any of the task's own logic ran.
        The request was never marked FAILED and stayed PENDING forever, which is
        also why the studies report could get stuck in an endless loading state
        (see ``digitalmeal.my_dm.studies.views.StudyStatisticsView``).
        """
        stats_request = StatisticsRequest.objects.create(
            status=StatisticsRequest.States.PENDING,
        )
        _corrupt_public_id(stats_request.pk)
        mock_get_data.return_value = []

        result = compute_tiktok_wh_statistics_from_donation(
            statistics_scope=StatisticsScope.INTERVAL,
            statistics_request_id=stats_request.pk,
        )

        self.assertEqual(result["status"], "success")

        # Avoid `refresh_from_db()` / any full-row fetch here - it would
        # reload `public_id` too and hit the exact same crash, this time
        # in the test's own assertions.
        updated = StatisticsRequest.objects.defer("public_id").get(pk=stats_request.pk)
        self.assertEqual(updated.status, StatisticsRequest.States.FAILED)
        self.assertEqual(updated.status_detail, "No data in watch history")
