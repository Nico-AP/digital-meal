from datetime import UTC, datetime

from ddm.datadonation.models import DataDonation
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from digitalmeal.education.tool.tests.factories import (
    BaseModuleFactory,
    ClassroomFactory,
    ClassroomParticipantFactory,
    SubModuleFactory,
    TeacherFactory,
)
from digitalmeal.shared.tests.factories import (
    DataDonationFactory,
    DonationBlueprintFactory,
    UserFactory,
)


class TestOwnershipRequiredMixin(TestCase):
    """Tests ``OwnershipRequiredMixin``, using the class expired page."""

    @classmethod
    def setUpTestData(cls):
        cls.classroom = ClassroomFactory()
        cls.url = reverse("class_expired", kwargs={"url_id": cls.classroom.url_id})

    def test_owner_has_access(self):
        self.client.force_login(self.classroom.owner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

    def test_other_teacher_is_denied(self):
        self.client.force_login(UserFactory())

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_superuser_has_access(self):
        self.client.force_login(UserFactory(is_superuser=True))

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

    def test_unknown_classroom_returns_404(self):
        self.client.force_login(self.classroom.owner)

        response = self.client.get(
            reverse("class_expired", kwargs={"url_id": "unknown"})
        )

        self.assertEqual(response.status_code, 404)


class TestProfileView(TestCase):
    def test_profile_shows_teacher_of_logged_in_user(self):
        TeacherFactory()  # of another user
        teacher = TeacherFactory()
        self.client.force_login(teacher.user)

        response = self.client.get(reverse("profile"))

        self.assertEqual(response.context["teacher"], teacher)

    def test_redirects_to_login_when_logged_out(self):
        url = reverse("profile")

        response = self.client.get(url)

        self.assertRedirects(response, f"{reverse('account_login')}?next={url}")


class TestToolMainPage(TestCase):
    def test_own_classes_are_split_into_active_and_archived(self):
        user = UserFactory()
        active = ClassroomFactory(owner=user)
        archived = ClassroomFactory(owner=user, expiry_date=timezone.now())
        ClassroomFactory()  # of another teacher
        self.client.force_login(user)

        response = self.client.get(reverse("tool_main_page"))

        self.assertEqual(response.context["active_classes"], [active])
        self.assertEqual(response.context["archived_classes"], [archived])

    def test_redirects_to_login_when_logged_out(self):
        url = reverse("tool_main_page")

        response = self.client.get(url)

        self.assertRedirects(response, f"{reverse('account_login')}?next={url}")


class TestClassroomDetail(TestCase):
    def test_active_classroom_is_shown_to_owner(self):
        classroom = ClassroomFactory()
        self.client.force_login(classroom.owner)

        response = self.client.get(classroom.get_absolute_url())

        self.assertEqual(response.status_code, 200)

    def test_redirects_to_login_when_logged_out(self):
        url = ClassroomFactory(expiry_date=timezone.now()).get_absolute_url()

        response = self.client.get(url)

        self.assertRedirects(response, f"{reverse('account_login')}?next={url}")

    def test_other_teacher_is_denied_before_any_redirect(self):
        self.client.force_login(UserFactory())

        for classroom in (
            ClassroomFactory(expiry_date=timezone.now()),
            ClassroomFactory(base_module=None),
        ):
            with self.subTest(classroom=classroom.name):
                response = self.client.get(classroom.get_absolute_url())

                self.assertEqual(response.status_code, 403)

    def test_classroom_without_module_redirects_to_assign_module(self):
        classroom = ClassroomFactory(base_module=None)
        self.client.force_login(classroom.owner)

        response = self.client.get(classroom.get_absolute_url())

        self.assertRedirects(
            response,
            reverse("class_assign_module", kwargs={"url_id": classroom.url_id}),
        )

    def test_expired_classroom_redirects_to_class_expired(self):
        classroom = ClassroomFactory(expiry_date=timezone.now())
        self.client.force_login(classroom.owner)

        response = self.client.get(classroom.get_absolute_url())

        self.assertRedirects(
            response, reverse("class_expired", kwargs={"url_id": classroom.url_id})
        )

    def test_expired_test_participation_class_is_shown(self):
        classroom = ClassroomFactory(
            expiry_date=timezone.now(), is_test_participation_class=True
        )
        self.client.force_login(classroom.owner)

        response = self.client.get(classroom.get_absolute_url())

        self.assertEqual(response.status_code, 200)

    def test_participation_urls_include_class_and_selected_sub_modules(self):
        classroom = ClassroomFactory(
            base_module__ddm_path="https://ddm.example.com/",
            base_module__test_class_url_id="TESTCLASS1",
        )
        sub_module = SubModuleFactory(
            base_module=classroom.base_module, url_parameter="sm"
        )
        classroom.sub_modules.add(sub_module)
        self.client.force_login(classroom.owner)

        response = self.client.get(classroom.get_absolute_url())

        self.assertEqual(
            response.context["participation_url"],
            f"https://ddm.example.com/?class={classroom.url_id}&sm=1",
        )
        self.assertEqual(
            response.context["test_participation_url"],
            "https://ddm.example.com/?class=TESTCLASS1&sm=1",
        )

    def test_overview_counts_participations_and_extracted_donations(self):
        classroom = ClassroomFactory()
        blueprint = DonationBlueprintFactory(
            project=classroom.get_related_donation_project(), name="watch_history"
        )
        time_submitted = datetime(2025, 4, 4, 12, 0, tzinfo=UTC)
        finished = ClassroomParticipantFactory(classroom=classroom, completed=True)
        donation = DataDonationFactory(participant=finished, blueprint=blueprint)
        DataDonation.objects.filter(pk=donation.pk).update(
            time_submitted=time_submitted
        )
        not_finished = ClassroomParticipantFactory(classroom=classroom)
        DataDonationFactory(
            participant=not_finished,
            blueprint=blueprint,
            data_extraction_state=DataDonation.DataExtractionState.FAILED,
        )
        self.client.force_login(classroom.owner)

        response = self.client.get(classroom.get_absolute_url())

        self.assertEqual(response.context["n_finished"], 1)
        self.assertEqual(response.context["n_not_finished"], 1)
        self.assertEqual(response.context["n_donations"], {"watch_history": 1})
        self.assertEqual(
            response.context["donation_dates"], ["2025-04-04T12:00:00.000000Z"]
        )

    def test_overview_is_empty_without_participants(self):
        classroom = ClassroomFactory()
        self.client.force_login(classroom.owner)

        response = self.client.get(classroom.get_absolute_url())

        self.assertNotIn("n_finished", response.context)


class TestClassroomCreate(TestCase):
    def test_created_classroom_is_owned_by_user_and_needs_module(self):
        user = UserFactory()
        self.client.force_login(user)

        response = self.client.post(
            reverse("class_create"),
            {
                "name": "Klasse 1a",
                "school_level": "primary",
                "school_year": 10,
                "subject": "languages",
                "instruction_format": "regular",
                "agb_agree": True,
            },
        )

        classroom = user.classroom_set.get()
        self.assertRedirects(
            response,
            reverse("class_assign_module", kwargs={"url_id": classroom.url_id}),
        )

    def test_redirects_to_login_when_logged_out(self):
        url = reverse("class_create")

        response = self.client.get(url)

        self.assertRedirects(response, f"{reverse('account_login')}?next={url}")


class TestClassroomAssignModule(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.classroom = ClassroomFactory(base_module=None)
        cls.base_module = BaseModuleFactory()
        cls.url = reverse(
            "class_assign_module", kwargs={"url_id": cls.classroom.url_id}
        )

    def test_only_active_modules_are_offered(self):
        BaseModuleFactory(active=False)
        self.client.force_login(self.classroom.owner)

        response = self.client.get(self.url)

        self.assertQuerySetEqual(
            response.context["active_base_modules"], [self.base_module]
        )

    def test_owner_can_assign_module(self):
        self.client.force_login(self.classroom.owner)

        response = self.client.post(self.url, {"base_module": self.base_module.pk})

        self.assertRedirects(response, self.classroom.get_absolute_url())
        self.classroom.refresh_from_db()
        self.assertEqual(self.classroom.base_module, self.base_module)

    def test_assigned_module_cannot_be_replaced(self):
        classroom = ClassroomFactory()
        original_module = classroom.base_module
        self.client.force_login(classroom.owner)

        response = self.client.post(
            reverse("class_assign_module", kwargs={"url_id": classroom.url_id}),
            {"base_module": self.base_module.pk},
        )

        self.assertRedirects(response, classroom.get_absolute_url())
        classroom.refresh_from_db()
        self.assertEqual(classroom.base_module, original_module)

    def test_other_teacher_cannot_assign_module(self):
        self.client.force_login(UserFactory())

        response = self.client.post(self.url, {"base_module": self.base_module.pk})

        self.assertEqual(response.status_code, 403)
        self.classroom.refresh_from_db()
        self.assertIsNone(self.classroom.base_module)

    def test_superuser_assigning_module_keeps_owner(self):
        owner = self.classroom.owner
        self.client.force_login(UserFactory(is_superuser=True))

        self.client.post(self.url, {"base_module": self.base_module.pk})

        self.classroom.refresh_from_db()
        self.assertEqual(self.classroom.base_module, self.base_module)
        self.assertEqual(self.classroom.owner, owner)

    def test_redirects_to_login_when_logged_out(self):
        response = self.client.get(self.url)

        self.assertRedirects(response, f"{reverse('account_login')}?next={self.url}")
