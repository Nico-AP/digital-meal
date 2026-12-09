from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from ddm.datadonation.models import DataDonation
from django.test import TestCase, override_settings
from django.utils import timezone

from digitalmeal.education.tool.models import Classroom
from digitalmeal.education.tool.tests.factories import (
    ClassroomFactory,
    ClassroomParticipantFactory,
)
from digitalmeal.shared.tests.factories import DataDonationFactory, ParticipantFactory

ZURICH = ZoneInfo("Europe/Zurich")
MARCH_2025 = (date(2025, 3, 1), date(2025, 3, 31))


@override_settings(TIME_ZONE="Europe/Zurich")
class TestClassroom(TestCase):
    def test_classroom_is_active_before_expiry(self):
        classroom = ClassroomFactory(expiry_date=timezone.now() + timedelta(hours=1))

        self.assertTrue(classroom.is_active)

    def test_classroom_is_inactive_after_expiry(self):
        classroom = ClassroomFactory(expiry_date=timezone.now() - timedelta(hours=1))

        self.assertFalse(classroom.is_active)

    def test_test_participation_class_is_active_after_expiry(self):
        classroom = ClassroomFactory(
            expiry_date=timezone.now() - timedelta(hours=1),
            is_test_participation_class=True,
        )

        self.assertTrue(classroom.is_active)

    def test_classroom_participants_are_those_of_class_in_module_project(self):
        classroom = ClassroomFactory()
        participant = ClassroomParticipantFactory(classroom=classroom)
        ClassroomParticipantFactory(
            classroom=ClassroomFactory(base_module=classroom.base_module)
        )
        ParticipantFactory(url_parameter={"class": classroom.url_id})  # other project

        self.assertQuerySetEqual(classroom.get_classroom_participants(), [participant])

    def test_participation_stats_count_started_and_finished_participations(self):
        classroom = ClassroomFactory()
        start = datetime(2025, 4, 1, tzinfo=ZURICH)
        for day, completed in [(1, True), (2, True), (3, False)]:
            ClassroomParticipantFactory(
                classroom=classroom,
                start_time=start + timedelta(days=day),
                end_time=start + timedelta(days=day, hours=1) if completed else None,
                completed=completed,
            )

        self.assertEqual(
            classroom.get_participation_stats(),
            {
                "n_started": 3,
                "n_finished": 2,
                "completion_rate": 0.7,
                "last_started": start + timedelta(days=3),
                "last_completed": start + timedelta(days=2, hours=1),
            },
        )

    def test_participation_stats_without_module_are_empty(self):
        classroom = ClassroomFactory(base_module=None)

        self.assertEqual(
            classroom.get_participation_stats(),
            {
                "n_started": 0,
                "n_finished": 0,
                "completion_rate": 0,
                "last_started": None,
                "last_completed": None,
            },
        )

    def test_previous_month_is_first_to_last_day_of_previous_month(self):
        interval = Classroom.get_previous_month(
            datetime(2025, 4, 4, 14, 30, tzinfo=ZURICH)
        )

        self.assertEqual(interval, MARCH_2025)

    def test_previous_month_of_january_is_december_of_previous_year(self):
        interval = Classroom.get_previous_month(datetime(2025, 1, 15, tzinfo=ZURICH))

        self.assertEqual(interval, (date(2024, 12, 1), date(2024, 12, 31)))

    def test_previous_month_is_determined_in_local_time(self):
        # 1 April 00:30 in Zurich is still 31 March in UTC.
        interval = Classroom.get_previous_month(
            datetime(2025, 3, 31, 22, 30, tzinfo=UTC)
        )

        self.assertEqual(interval, MARCH_2025)

    def test_reference_interval_is_previous_month_of_first_donation(self):
        classroom = ClassroomFactory()
        for time_submitted in [
            datetime(2025, 4, 4, 14, 30, tzinfo=ZURICH),
            datetime(2025, 5, 2, tzinfo=ZURICH),
        ]:
            participant = ClassroomParticipantFactory(classroom=classroom)
            donation = DataDonationFactory(participant=participant)
            DataDonation.objects.filter(pk=donation.pk).update(
                time_submitted=time_submitted
            )

        interval = classroom.get_reference_interval()

        self.assertEqual(interval, MARCH_2025)
        classroom.refresh_from_db()
        self.assertEqual(classroom.report_ref_end_date, date(2025, 3, 31))

    def test_reference_interval_without_donations_is_empty(self):
        classroom = ClassroomFactory()

        self.assertEqual(classroom.get_reference_interval(), (None, None))

    def test_reference_interval_uses_stored_end_date(self):
        classroom = ClassroomFactory(report_ref_end_date=date(2025, 3, 31))

        self.assertEqual(classroom.get_reference_interval(), MARCH_2025)

    def test_reference_interval_of_test_class_is_previous_month_and_not_stored(self):
        classroom = ClassroomFactory(is_test_participation_class=True)

        with patch(
            "django.utils.timezone.now",
            return_value=datetime(2025, 4, 4, tzinfo=ZURICH),
        ):
            interval = classroom.get_reference_interval()

        self.assertEqual(interval, MARCH_2025)
        classroom.refresh_from_db()
        self.assertIsNone(classroom.report_ref_end_date)
