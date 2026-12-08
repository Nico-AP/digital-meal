import factory

from digitalmeal.my_dm.statistics.models import (
    StatisticsRequest,
    StatisticsScope,
    TikTokWatchHistoryStatistics,
)


class StatisticsRequestFactory(factory.django.DjangoModelFactory):
    """Creates a request without a profile or participant.

    Pass ``participant=...`` (study flow) or ``profile=...`` (MDM flow) to
    attach it to the requester the test needs.
    """

    class Meta:
        model = StatisticsRequest


class TikTokWatchHistoryStatisticsFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TikTokWatchHistoryStatistics

    request = factory.SubFactory(StatisticsRequestFactory)
    scope = StatisticsScope.INTERVAL
