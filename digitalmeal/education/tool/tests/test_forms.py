from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory, TestCase
from django.urls import reverse

from digitalmeal.education.tool.forms import (
    ClassroomCreateForm,
    ClassroomModuleForm,
    SimpleSignupForm,
)
from digitalmeal.education.tool.models import (
    InstructionFormats,
    SchoolLevels,
    SchoolSubjects,
    Teacher,
)
from digitalmeal.education.tool.tests.factories import (
    BaseModuleFactory,
    SubModuleFactory,
    TeacherFactory,
)
from digitalmeal.shared.tests.factories import DEFAULT_PASSWORD, UserFactory

User = get_user_model()

SIGNUP_DATA = {
    "first_name": "Pirmin",
    "name": "Passugg",
    "canton": "GR",
    "school_name": "Kanti",
    "email": "new@example.com",
    "email2": "new@example.com",
    "password1": "SecurePass123!",
    "password2": "SecurePass123!",
}


class TestSimpleSignupForm(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher = TeacherFactory(user__email="teacher@example.com")

    def create_valid_form(self, email="new@example.com"):
        form = SimpleSignupForm(data={**SIGNUP_DATA, "email": email, "email2": email})
        form.is_valid()
        return form

    def create_request(self, data):
        request = RequestFactory().post("/accounts/signup/", data=data)
        SessionMiddleware(lambda r: None).process_request(request)
        request.session.save()
        request.user = AnonymousUser()
        return request

    def test_form_is_valid_with_empty_honeypot(self):
        form = SimpleSignupForm(data={**SIGNUP_DATA, "mobile_phone_number": ""})

        self.assertTrue(form.is_valid(), form.errors)

    def test_form_is_valid_when_honeypot_is_not_submitted(self):
        form = SimpleSignupForm(data=SIGNUP_DATA)

        self.assertTrue(form.is_valid(), form.errors)

    def test_form_is_invalid_when_honeypot_is_filled(self):
        form = SimpleSignupForm(
            data={**SIGNUP_DATA, "mobile_phone_number": "+41791234567"}
        )

        self.assertFalse(form.is_valid())
        self.assertIn("mobile_phone_number", form.errors)

    def test_honeypot_is_not_in_field_order(self):
        self.assertNotIn("mobile_phone_number", SimpleSignupForm.field_order)

    def test_form_is_invalid_when_canton_is_placeholder_value(self):
        # The first canton choice is the placeholder ("", "bitte auswählen").
        form = SimpleSignupForm(data={**SIGNUP_DATA, "canton": ""})

        self.assertFalse(form.is_valid())
        self.assertIn("canton", form.errors)

    def test_form_is_invalid_when_canton_is_unrecognised(self):
        form = SimpleSignupForm(data={**SIGNUP_DATA, "canton": "XX"})

        self.assertFalse(form.is_valid())
        self.assertIn("canton", form.errors)

    def test_save_returns_none_without_teacher_when_signup_fails(self):
        form = self.create_valid_form()

        with (
            patch("allauth.account.forms.SignupForm.save", return_value=None),
            patch.object(form, "create_teacher") as create_teacher,
        ):
            result = form.save(MagicMock())

        self.assertIsNone(result)
        create_teacher.assert_not_called()

    def test_teacher_already_exists_for_email_of_teacher(self):
        # Set cleaned_data directly: is_valid() would reject the registered email.
        form = SimpleSignupForm()
        form.cleaned_data = {"email": "teacher@example.com"}

        self.assertTrue(form.teacher_already_exists())

    def test_teacher_does_not_exist_for_unknown_email(self):
        form = SimpleSignupForm()
        form.cleaned_data = {"email": "nobody@example.com"}

        self.assertFalse(form.teacher_already_exists())

    def test_try_save_creates_user_and_teacher_for_new_email(self):
        form = self.create_valid_form()

        user, response = form.try_save(self.create_request(SIGNUP_DATA))

        self.assertIsNone(response)
        self.assertEqual(user.email, "new@example.com")
        self.assertTrue(user.check_password(SIGNUP_DATA["password1"]))
        teacher = Teacher.objects.get(user=user)
        self.assertEqual(
            (teacher.first_name, teacher.name, teacher.canton, teacher.school_name),
            (
                SIGNUP_DATA["first_name"],
                SIGNUP_DATA["name"],
                SIGNUP_DATA["canton"],
                SIGNUP_DATA["school_name"],
            ),
        )

    def test_try_save_sets_password_and_creates_teacher_for_account_without_teacher(
        self,
    ):
        user = UserFactory(email="nopwd@example.com")
        user.set_unusable_password()
        user.save()
        data = {**SIGNUP_DATA, "email": user.email, "email2": user.email}
        form = self.create_valid_form(email=user.email)

        form.try_save(self.create_request(data))

        user.refresh_from_db()
        self.assertTrue(user.check_password(SIGNUP_DATA["password1"]))
        self.assertTrue(Teacher.objects.filter(user=user).exists())

    def test_signup_with_email_of_existing_teacher_leaves_teacher_unchanged(self):
        # Goes through the signup view: allauth's enumeration prevention needs
        # the request context its middleware sets up.
        email = self.teacher.user.email
        data = {**SIGNUP_DATA, "email": email, "email2": email}

        response = self.client.post(reverse("account_signup"), data)

        self.assertEqual(response.status_code, 302)
        self.teacher.user.refresh_from_db()
        self.assertTrue(self.teacher.user.check_password(DEFAULT_PASSWORD))
        self.assertEqual(User.objects.filter(email=email).count(), 1)
        self.assertEqual(Teacher.objects.filter(user__email=email).count(), 1)


class TestClassroomCreateForm(TestCase):
    CLASSROOM_DATA = {
        "name": "Klasse 1a",
        "school_level": SchoolLevels.PRIMARY,
        "school_year": 10,
        "subject": SchoolSubjects.LANGUAGE,
        "instruction_format": InstructionFormats.REGULAR,
        "agb_agree": True,
    }

    def test_form_is_valid_when_terms_are_accepted(self):
        form = ClassroomCreateForm(data=self.CLASSROOM_DATA)

        self.assertTrue(form.is_valid(), form.errors)

    def test_form_is_invalid_when_terms_are_not_accepted(self):
        form = ClassroomCreateForm(data={**self.CLASSROOM_DATA, "agb_agree": False})

        self.assertFalse(form.is_valid())
        self.assertIn("agb_agree", form.errors)


class TestClassroomModuleForm(TestCase):
    def test_form_is_invalid_without_base_module(self):
        form = ClassroomModuleForm(data={})

        self.assertFalse(form.is_valid())
        self.assertIn("base_module", form.errors)

    def test_only_active_sub_modules_of_base_module_are_kept(self):
        base_module = BaseModuleFactory()
        active = SubModuleFactory(base_module=base_module)
        inactive = SubModuleFactory(base_module=base_module, active=False)
        of_other_module = SubModuleFactory()

        form = ClassroomModuleForm(
            data={
                "base_module": base_module.pk,
                "sub_modules": [active.pk, inactive.pk, of_other_module.pk],
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["sub_modules"], [active])
