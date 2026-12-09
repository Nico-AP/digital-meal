from ddm.datadonation.models import DataDonation
from django.conf import settings
from django.test import TestCase

from digitalmeal.my_dm.datadonation.utils import get_tiktok_wh_data
from digitalmeal.shared.tests.factories import (
    DataDonationFactory,
    DonationProjectFactory,
    ParticipantFactory,
)

WATCH_HISTORY = [{"Date": "2024-01-15 10:00:00", "Link": "video123"}]
WH_BP_NAME = settings.MDM_DDM_TIKTOK_WH_BP_NAME


class TestGetTiktokWhData(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.participant = ParticipantFactory()
        cls.project = cls.participant.project

    def test_returns_decrypted_watch_history(self):
        DataDonationFactory(
            participant=self.participant,
            blueprint__name=WH_BP_NAME,
            data=WATCH_HISTORY,
        )

        data = get_tiktok_wh_data(self.participant, self.project.pk)

        self.assertEqual(data, WATCH_HISTORY)

    def test_returns_watch_history_of_blueprint_variants(self):
        for suffix in ("_backup", "_txt", "_old"):
            with self.subTest(suffix=suffix):
                participant = ParticipantFactory(project=self.project)
                DataDonationFactory(
                    participant=participant,
                    blueprint__name=WH_BP_NAME + suffix,
                    data=WATCH_HISTORY,
                )

                data = get_tiktok_wh_data(participant, self.project.pk)

                self.assertEqual(data, WATCH_HISTORY)

    def test_uses_tiktok_project_when_no_project_is_given(self):
        project = DonationProjectFactory(slug=settings.MDM_DDM_TIKTOK_PROJECT_SLUG)
        participant = ParticipantFactory(project=project)
        DataDonationFactory(
            participant=participant,
            blueprint__name=WH_BP_NAME,
            data=WATCH_HISTORY,
        )

        data = get_tiktok_wh_data(participant, None)

        self.assertEqual(data, WATCH_HISTORY)

    def test_ignores_donation_of_other_blueprint(self):
        DataDonationFactory(
            participant=self.participant,
            blueprint__name="searches",
            data=WATCH_HISTORY,
        )

        self.assertIsNone(get_tiktok_wh_data(self.participant, self.project.pk))

    def test_ignores_donation_without_extracted_data(self):
        DataDonationFactory(
            participant=self.participant,
            blueprint__name=WH_BP_NAME,
            data=WATCH_HISTORY,
            data_extraction_state=DataDonation.DataExtractionState.FAILED,
        )

        self.assertIsNone(get_tiktok_wh_data(self.participant, self.project.pk))

    def test_returns_none_without_donation(self):
        self.assertIsNone(get_tiktok_wh_data(self.participant, self.project.pk))
