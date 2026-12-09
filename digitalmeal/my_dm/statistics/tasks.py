import logging

from celery import shared_task
from ddm.projects.models import DonationProject

from digitalmeal.my_dm.datadonation.utils import get_tiktok_wh_data
from digitalmeal.my_dm.statistics.models.base import StatisticsRequest, StatisticsScope
from digitalmeal.my_dm.statistics.models.tiktok import TikTokWatchHistoryStatistics
from digitalmeal.my_dm.statistics.services.tiktok_statistics import (
    WatchHistoryStatisticsGenerator,
)

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3)
def compute_tiktok_wh_statistics_from_donation(
    self,
    statistics_scope: StatisticsScope = StatisticsScope.FULL,
    statistics_request_id: int | None = None,
    ddm_project_id: int | None = None,
) -> dict | None:
    """Compute TikTok watch history statistics asynchronously.

    Args:
        self: Celery task instance (bound task)
        statistics_scope: Scope of the statistics request
        statistics_request_id: The ID of the statistics request object
        ddm_project_id: DDM project pk - used to retrieve correct donation;
            if not provided, the default MDM DDM project will be used.

    Returns:
        dict: Statistics computation result with status and stats_id
    """
    # Note: `public_id` is excluded here because a corrupted value in that column
    # on production has been observed to raise an unhandled ValueError
    # ("badly formed hexadecimal UUID string") before any application code
    # can run, crashing the task (no retry, no set_failed()).
    # The issue has since been fixed, but the value is still deferred for
    # defensiveness.
    statistics_request = (
        StatisticsRequest.objects.defer("public_id")
        .filter(pk=statistics_request_id)
        .first()
    )
    if not statistics_request:
        logger.error("StatisticsRequest %s not found, aborting.", statistics_request_id)
        return None

    participant = statistics_request.participant

    try:
        watch_history_data = get_tiktok_wh_data(participant, ddm_project_id)

        if not watch_history_data:
            statistics_request.set_failed(status_detail="No data in watch history")
            logger.info(
                "Received no data in watch history (statistics request: %s)",
                statistics_request.pk,
            )
            return {
                "status": "success",
                "statistics_request_id": str(statistics_request.pk),
                "stats_id": None,
            }

        stats_dict = WatchHistoryStatisticsGenerator(
            watch_history_data,
            scope=statistics_scope,
        ).generate_all()

        stats = TikTokWatchHistoryStatistics(
            request=statistics_request,
            **stats_dict,
        )
        stats.save()
        statistics_request.set_success()

        logger.info(
            "Successfully computed statistics for request %s. Stats ID: %s",
            statistics_request.pk,
            stats.public_id,
        )

        return {
            "status": "success",
            "statistics_request_id": str(statistics_request.pk),
            "stats_id": str(stats.public_id),
        }

    except DonationProject.DoesNotExist as e:
        # A retry won't make a missing project appear.
        logger.warning(
            "Donation project not found for request %s: %s", statistics_request.pk, e
        )
        statistics_request.set_failed(status_detail="Donation project not found")
        return None

    except Exception as e:
        logger.warning(
            "Failed to compute statistics for request %s: %s", statistics_request_id, e
        )
        # Check the retries here: once they run out, retry(exc=e) re-raises e
        # instead of MaxRetriesExceededError.
        if self.request.retries >= self.max_retries:
            statistics_request.set_failed()
            raise

        statistics_request.set_retrying()
        # Retry with exponential backoff
        raise self.retry(
            countdown=min(60 * (2**self.request.retries), 300),
            exc=e,
        ) from e
