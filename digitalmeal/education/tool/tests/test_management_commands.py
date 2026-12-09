from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from ddm.datadonation.models import DataDonation
from ddm.logging.models import ExceptionLogEntry
from ddm.questionnaire.models import QuestionnaireResponse, SingleChoiceQuestion
from django.conf import settings
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from digitalmeal.shared.tests.factories import (
    DataDonationFactory,
    DonationProjectFactory,
    ParticipantFactory,
)


@override_settings(DAYS_TO_DONATION_DELETION=180)
class TestCleanParticipantsCommand(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.project = DonationProjectFactory()
        usage_consent_question = SingleChoiceQuestion.objects.create(
            project=cls.project,
            name="Usage Consent Question",
            variable_name="usage_dd_consent",
        )
        quest_consent_question = SingleChoiceQuestion.objects.create(
            project=cls.project,
            name="Questionnaire Consent Question",
            variable_name="quest_dd_consent",
        )
        other_question = SingleChoiceQuestion.objects.create(
            project=cls.project, name="Other Question", variable_name="other_var"
        )
        cls.usage_key = usage_consent_question.get_response_keys()[0]
        cls.quest_key = quest_consent_question.get_response_keys()[0]
        cls.other_key = other_question.get_response_keys()[0]

    def create_participant(self, response_data, days_ago=None):
        """Create a participant with one questionnaire response and one donation."""
        if days_ago is None:
            days_ago = settings.DAYS_TO_DONATION_DELETION
        participant = ParticipantFactory(
            project=self.project,
            start_time=timezone.now() - timedelta(days=days_ago),
        )
        QuestionnaireResponse.objects.create(
            project=self.project, participant=participant, data=response_data
        )
        DataDonationFactory(participant=participant)
        return participant

    def assert_data_exists(self, participant, donation, response):
        self.assertEqual(
            (
                DataDonation.objects.filter(participant=participant).exists(),
                QuestionnaireResponse.objects.filter(participant=participant).exists(),
            ),
            (donation, response),
        )

    def test_keeps_data_with_full_consent(self):
        participant = self.create_participant({self.usage_key: 1, self.quest_key: 1})

        call_command("clean_participants")

        self.assert_data_exists(participant, donation=True, response=True)

    def test_deletes_data_without_consent(self):
        participant = self.create_participant({self.usage_key: 0, self.quest_key: 0})

        call_command("clean_participants")

        self.assert_data_exists(participant, donation=False, response=False)

    def test_keeps_data_with_consent_given_as_string(self):
        participant = self.create_participant(
            {self.usage_key: "1", self.quest_key: "1"}
        )

        call_command("clean_participants")

        self.assert_data_exists(participant, donation=True, response=True)

    def test_deletes_only_response_without_questionnaire_consent(self):
        participant = self.create_participant({self.usage_key: 1, self.quest_key: 0})

        call_command("clean_participants")

        self.assert_data_exists(participant, donation=True, response=False)

    def test_deletes_only_donation_without_usage_consent(self):
        participant = self.create_participant({self.usage_key: 0, self.quest_key: 1})

        call_command("clean_participants")

        self.assert_data_exists(participant, donation=False, response=True)

    def test_keeps_data_when_consent_variables_are_missing(self):
        participant = self.create_participant({self.other_key: 1})

        call_command("clean_participants")

        self.assert_data_exists(participant, donation=True, response=True)

    def test_keeps_participant_not_yet_due(self):
        participant = self.create_participant(
            {self.usage_key: 0, self.quest_key: 0},
            days_ago=settings.DAYS_TO_DONATION_DELETION - 5,
        )

        call_command("clean_participants")

        self.assert_data_exists(participant, donation=True, response=True)

    def test_participant_due_is_cleaned_shortly_after_local_midnight(self):
        # 00:30 in Zurich is still the previous day in UTC.
        local_half_past_midnight = datetime(2026, 12, 9, 23, 30, tzinfo=UTC)
        with patch("django.utils.timezone.now", return_value=local_half_past_midnight):
            participant = self.create_participant(
                {self.usage_key: 0, self.quest_key: 0}
            )

            call_command("clean_participants")

        self.assert_data_exists(participant, donation=False, response=False)

    def test_participant_without_response_is_not_cleaned(self):
        donation = DataDonationFactory(
            participant__project=self.project,
            participant__start_time=timezone.now()
            - timedelta(days=settings.DAYS_TO_DONATION_DELETION),
        )

        call_command("clean_participants")

        self.assertTrue(DataDonation.objects.filter(pk=donation.pk).exists())

    def test_participant_with_empty_response_is_not_cleaned(self):
        participant = self.create_participant({})

        call_command("clean_participants")

        self.assert_data_exists(participant, donation=True, response=True)

    def test_job_log_is_created_for_each_project(self):
        other_project = DonationProjectFactory()
        self.create_participant({self.usage_key: 0, self.quest_key: 0})

        call_command("clean_participants")

        for project in (self.project, other_project):
            with self.subTest(project=project.name):
                self.assertEqual(
                    ExceptionLogEntry.objects.filter(
                        project=project,
                        exception_type="CRONJOB PARTICIPANT CLEANING",
                    ).count(),
                    1,
                )
