from allauth.account.forms import SignupForm
from allauth.account.internal import flows
from django import forms
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _

from .models import Classroom, SwissCantons, Teacher

cantons = SwissCantons.choices
cantons.insert(0, ("", _("bitte auswählen")))


class SimpleSignupForm(SignupForm):
    name = forms.CharField(
        max_length=50,
        label=_("Nachname"),
        widget=forms.TextInput(attrs={"placeholder": _("Ihr Nachname")}),
    )
    first_name = forms.CharField(
        max_length=50,
        label=_("Vorname"),
        widget=forms.TextInput(attrs={"placeholder": _("Ihr Vorname")}),
    )
    canton = forms.ChoiceField(
        choices=cantons,
        label=_("Kanton"),
        help_text=_("Kanton, in dem Sie hauptsächlich unterrichten"),
    )
    school_name = forms.CharField(
        max_length=100,
        label=_("Schule"),
        widget=forms.TextInput(
            attrs={"placeholder": _("Name der Schule, an der Sie unterrichten")}
        ),
    )

    # Used as honeypot field
    mobile_phone_number = forms.CharField(
        required=False,
        max_length=12,
        label=_(""),
        widget=forms.TextInput(
            attrs={
                "placeholder": _("Ihre Mobilnummer"),
                "class": "signup-phone-number",
                "tabindex": "-1",
                "autocomplete": "off",
            }
        ),
    )

    field_order = [
        "first_name",
        "name",
        "canton",
        "school_name",
        "email",
        "email2",
        "password1",
        "password2",
    ]

    def clean_mobile_phone_number(self):
        # Catch bots (honeypot field)
        value = self.cleaned_data.get("mobile_phone_number")
        if value:
            raise forms.ValidationError(_("Registrierung fehlgeschlagen."))
        return value

    def save(self, request):
        if not self.teacher_already_exists():
            email = self.cleaned_data.get("email")
            password = self.cleaned_data.get("password1")
            if email and password:
                # An account with this email exists but has no Teacher profile.
                # Update the password in-place instead of delegating to allauth,
                # which would try to INSERT a duplicate row and hit the unique
                # email constraint.
                User = get_user_model()  # noqa: N806
                try:
                    existing_user = User.objects.get(email=email)
                    existing_user.set_password(password)
                    existing_user.save()
                    self.create_teacher(request, existing_user)
                    return existing_user
                except User.DoesNotExist:
                    pass
            # No pre-existing account — fall through to standard allauth signup.
            self.account_already_exists = False
        self.cleaned_data["username"] = self.cleaned_data.get("email", None)
        user = super().save(request)
        if not user:
            return None

        self.create_teacher(request, user)
        return user

    def create_teacher(self, request, user):
        # TODO: Check if can be simplified (use self.cleaned_data directly)
        form_input = SimpleSignupForm(request.POST)
        if form_input.is_valid():
            Teacher.objects.create(
                user=user,
                name=form_input.cleaned_data["name"],
                first_name=form_input.cleaned_data["first_name"],
                canton=form_input.cleaned_data["canton"],
                school_name=form_input.cleaned_data["school_name"],
            )
            user.save()

    def teacher_already_exists(self) -> bool:
        email = self.cleaned_data.get("email")
        return Teacher.objects.filter(user__email=email).exists()

    def try_save(self, request):
        """Allow registration and setting of password, if user has an account
        but no teacher profile yet.

        Note: Overrides the parent method to allow registration and setting of password,
        if user has no teacher profile yet.
        """
        if self.account_already_exists and self.teacher_already_exists():
            email = self.cleaned_data.get("email")
            phone = None
            if "phone" in self._signup_fields:
                phone = self.cleaned_data.get("phone")
            resp = flows.signup.prevent_enumeration(request, email=email, phone=phone)
            user = None
        else:
            self.cleaned_data["username"] = self.cleaned_data.get("email", None)
            user = self.save(request)
            resp = None
        return user, resp


class ClassroomCreateForm(forms.ModelForm):
    class Meta:
        model = Classroom
        fields = [
            "name",
            "school_level",
            "school_year",
            "subject",
            "instruction_format",
            "agb_agree",
        ]
        widgets = {
            "name": forms.TextInput(
                attrs={"placeholder": _("Name/Bezeichnung der Klasse")}
            ),
            "base_module": forms.Select(
                attrs={"style": "width: 40%; min-width: 300px;"}
            ),
            "school_level": forms.Select(
                attrs={"style": "width: 40%; min-width: 300px;"}
            ),
            "subject": forms.Select(attrs={"style": "width: 40%; min-width: 300px;"}),
            "instruction_format": forms.Select(
                attrs={"style": "width: 40%; min-width: 300px;"}
            ),
        }
        labels = {
            "school_level": _("Zu welcher Schulstufe gehört die Klasse?"),
            "school_year": _("In welchem Schuljahr befindet sich die Klasse aktuell?"),
            "subject": _(
                "In welchem Fachbereich nutzen Sie das Lernmodul mit Ihrer Klasse?"
            ),
            "instruction_format": _("In welchem Format unterrichten Sie die Klasse?"),
            "agb_agree": _(
                "Bitte bestätigen Sie, dass Sie unsere Allgemeinen "
                "Geschäftsbedingungen (AGB) gelesen haben und ihnen zustimmen:"
            ),
        }
        help_texts = {
            "agb_agree": _(
                "Ich bin damit einverstanden, dass ich dieses Modul nur mit "
                "Schüler:innen verwende, die mindestens 14 Jahre alt sind. "
                "Zudem bestätige ich, dass ich die "
                '<a href="/agb" target="_blank">allgemeinen Geschäftsbedingungen</a> '
                "gelesen habe und damit einverstanden bin."
            )
        }

    def clean(self):
        cleaned_data = super().clean()
        agb_agreed = cleaned_data.get("agb_agree")
        if not agb_agreed:
            self.add_error(
                "agb_agree",
                _(
                    "Sie müssen bestätigen, dass Sie die Nutzungsbedingungen "
                    "gelesen haben und mit ihnen einverstanden sind."
                ),
            )


class ClassroomModuleForm(forms.ModelForm):
    class Meta:
        model = Classroom
        fields = ["base_module", "sub_modules"]

    def clean(self):
        cleaned_data = super().clean()
        base_module = cleaned_data.get("base_module")
        if base_module is None:
            # The base_module field already reports why it is missing.
            return cleaned_data

        allowed_sub_modules = base_module.get_active_sub_modules()
        cleaned_data["sub_modules"] = [
            sub_module
            for sub_module in cleaned_data.get("sub_modules", [])
            if sub_module in allowed_sub_modules
        ]
        return cleaned_data
