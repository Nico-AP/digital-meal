from datetime import timedelta

from ddm.logging.models import ExceptionLogEntry
from ddm.participation.models import Participant
from ddm.projects.models import DonationProject, ResearchProfile
from ddm.questionnaire.models import QuestionnaireResponse, SingleChoiceQuestion
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from digitalmeal.education.dashboard.views import ParticipationOverviewView
from digitalmeal.education.tool.tests.factories import (
    BaseModuleFactory,
    ClassroomFactory,
    ClassroomParticipantFactory,
    TeacherFactory,
)
from digitalmeal.shared.tests.factories import (
    DataDonationFactory,
    DonationBlueprintFactory,
    UserFactory,
)

User = get_user_model()


class DashboardViewTests(TestCase):
    """Tests for the DashboardView."""

    def setUp(self):
        """Set up test users."""
        # Create a regular user
        self.regular_user = User.objects.create_user(
            username="regular_user",
            email="regular_user@mail.com",
            password="testpass123",
        )

        # Create a staff user
        self.staff_user = User.objects.create_user(
            username="staff_user",
            email="staff_user@mail.com",
            password="testpass123",
            is_staff=True,
        )

    def test_unauthenticated_user_redirect(self):
        """Test that unauthenticated users are redirected to login."""
        url = reverse("dashboard")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)

    def test_non_staff_user_denied(self):
        """Test that authenticated non-staff users are denied access."""
        self.client.login(email="regular_user@mail.com", password="testpass123")
        url = reverse("dashboard")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)

    def test_staff_user_access(self):
        """Test that staff users can access the dashboard."""
        self.client.login(email="staff_user@mail.com", password="testpass123")
        url = reverse("dashboard")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard/dashboard.html")

    def test_superuser_access(self):
        """Test that superusers can access the dashboard."""
        User.objects.create_superuser(
            username="superuser",
            password="testpass123",
            email="super@test.com",
            is_staff=True,
        )
        self.client.login(email="super@test.com", password="testpass123")
        url = reverse("dashboard")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard/dashboard.html")


class ConsentLookupTests(TestCase):
    """Tests for ParticipationOverviewView.get_consent_lookup."""

    @classmethod
    def setUpTestData(cls):
        user = User.objects.create_user(
            username="owner", email="owner@mail.com", password="testpass123"
        )
        profile = ResearchProfile.objects.create(user=user)
        project = DonationProject.objects.create(
            name="Project", slug="project", owner=profile
        )
        question = SingleChoiceQuestion.objects.create(
            project=project,
            name="Usage Consent",
            variable_name="usage_dd_consent",
        )
        consent_key = question.get_response_keys()[0]

        cls.consenting = Participant.objects.create(
            project=project, start_time=timezone.now()
        )
        cls.declining = Participant.objects.create(
            project=project, start_time=timezone.now()
        )
        QuestionnaireResponse.objects.create(
            project=project, participant=cls.consenting, data={consent_key: 1}
        )
        QuestionnaireResponse.objects.create(
            project=project, participant=cls.declining, data={consent_key: 0}
        )

    def test_returns_only_consenting_participants(self):
        lookup = ParticipationOverviewView().get_consent_lookup(
            [self.consenting, self.declining]
        )
        self.assertEqual(lookup, {self.consenting.external_id})


class TestOverviewAccess(TestCase):
    def test_overviews_are_forbidden_for_non_staff_users(self):
        self.client.force_login(UserFactory())

        for name in (
            "dashboard_classroom_overview",
            "dashboard_teacher_overview",
            "dashboard_participation_overview",
            "dashboard_exception_overview",
        ):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))

                self.assertEqual(response.status_code, 403)


class DashboardTestCase(TestCase):
    """Logs in a staff user and creates a module whose project the staff owns.

    Owning the project keeps its researcher out of the teacher statistics.
    """

    def setUp(self):
        self.staff = UserFactory(is_staff=True)
        self.client.force_login(self.staff)
        self.module = BaseModuleFactory(
            name="TikTok", ddm_project__owner__user=self.staff
        )


class TestClassroomOverviewView(DashboardTestCase):
    def test_counts_only_classrooms_of_teachers(self):
        ClassroomFactory.create_batch(2, base_module=self.module)
        ClassroomFactory(
            base_module=self.module, expiry_date=timezone.now() - timedelta(days=1)
        )
        ClassroomFactory(base_module=self.module, is_test_participation_class=True)
        ClassroomFactory(base_module=self.module, owner=self.staff)

        response = self.client.get(reverse("dashboard_classroom_overview"))

        context = response.context
        self.assertEqual(
            (
                context["total_classrooms"],
                context["active_classrooms"],
                context["expired_classrooms"],
            ),
            (3, 2, 1),
        )
        self.assertEqual(
            list(context["classrooms_by_module"]),
            [
                {
                    "base_module__name": "TikTok",
                    "count": 3,
                    "n_active": 2,
                    "n_expired": 1,
                }
            ],
        )
        self.assertEqual(len(context["recent_classrooms"]), 3)


class TestTeacherOverviewView(DashboardTestCase):
    def test_counts_teachers_with_and_without_classroom(self):
        ClassroomFactory(base_module=self.module, owner=TeacherFactory().user)
        TeacherFactory()
        TeacherFactory(user=self.staff, canton="BE")

        response = self.client.get(reverse("dashboard_teacher_overview"))

        context = response.context
        self.assertEqual(context["teachers_with_classroom"], 1)
        self.assertEqual(context["teachers_without_classroom"], 1)
        self.assertEqual(len(context["recent_teachers"]), 2)
        self.assertEqual(
            list(context["teachers_by_canton"]), [{"canton": "AG", "count": 2}]
        )


class ModuleParticipationTestCase(DashboardTestCase):
    """Adds a class with two participants and a test class with one.

    Only the participants of the real class count.
    """

    def setUp(self):
        super().setUp()
        classroom = ClassroomFactory(base_module=self.module)
        self.project = classroom.get_related_donation_project()
        self.blueprint = DonationBlueprintFactory(
            project=self.project, name="Watch history"
        )
        self.first = ClassroomParticipantFactory(classroom=classroom, completed=True)
        self.second = ClassroomParticipantFactory(classroom=classroom)
        self.test_class_participant = ClassroomParticipantFactory(
            classroom=ClassroomFactory(
                base_module=self.module, is_test_participation_class=True
            ),
            completed=True,
        )


class TestParticipationOverviewView(ModuleParticipationTestCase):
    def test_summarizes_participation_and_donations_per_module(self):
        consent_key = SingleChoiceQuestion.objects.create(
            project=self.project,
            name="Usage Consent",
            variable_name="usage_dd_consent",
        ).get_response_keys()[0]
        for participant, consent in [
            (self.first, 1),
            (self.second, 0),
            (self.test_class_participant, 1),
        ]:
            DataDonationFactory(participant=participant, blueprint=self.blueprint)
            QuestionnaireResponse.objects.create(
                project=self.project,
                participant=participant,
                data={consent_key: consent},
            )

        response = self.client.get(reverse("dashboard_participation_overview"))

        context = response.context
        self.assertEqual(
            context["participants_by_module"],
            {
                "TikTok": {
                    "id": self.module.pk,
                    "classrooms": 1,
                    "total": 2,
                    "completed": 1,
                    "completion_rate": 50.0,
                    "avg_per_classroom": 2.0,
                    "blueprints": {
                        "Watch history": {
                            "n_uploaded": 2,
                            "n_donated": 1,
                            "donation_rate": 0.5,
                        }
                    },
                }
            },
        )
        self.assertEqual(
            (
                context["total_participants"],
                context["total_completed"],
                context["completion_rate"],
                context["avg_per_classroom"],
            ),
            (2, 1, 50.0, 2.0),
        )


class TestExceptionOverviewView(ModuleParticipationTestCase):
    def test_counts_participants_per_exception_type(self):
        for participant, exception_type, blueprint in [
            (self.first, "ZIP_READ_FAIL", None),
            (self.first, "ZIP_READ_FAIL", None),
            (self.second, "ZIP_READ_FAIL", None),
            (self.test_class_participant, "ZIP_READ_FAIL", None),
            (self.first, "PARSING_ERROR", self.blueprint),
        ]:
            ExceptionLogEntry.objects.create(
                project=self.project,
                participant=participant,
                blueprint=blueprint,
                exception_type=exception_type,
                message="Error",
            )

        response = self.client.get(reverse("dashboard_exception_overview"))

        self.assertEqual(
            response.context["exceptions_per_module"],
            {
                "TikTok": {
                    "general": {"FILE_PROCESSING_FAIL_GENERAL": 0, "ZIP_READ_FAIL": 2},
                    "blueprints": {
                        "Watch history": {
                            "MORE_THAN_ONE_KEY_MATCH": 0,
                            "NO_FILE_MATCH": 0,
                            "PARSING_ERROR": 1,
                            "STRING_CONVERSION_ERROR": 0,
                        }
                    },
                    "id": self.module.pk,
                }
            },
        )
