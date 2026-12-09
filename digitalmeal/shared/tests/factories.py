"""Factories for models used by both education and my_dm tests.

Covers the user model and the ddm models that make up a data donation:
User -> ResearchProfile -> DonationProject -> FileUploader -> DonationBlueprint
-> Participant -> DataDonation. Each factory creates its missing parents, so
``DataDonationFactory()`` alone builds a consistent chain. Pass an existing
parent (for example ``project=...``) to attach new objects to it instead.
"""

import factory
from ddm.datadonation.models import DataDonation, DonationBlueprint, FileUploader
from ddm.datadonation.schemas import JSONParserConfig
from ddm.participation.models import Participant
from ddm.projects.models import DonationProject, ResearchProfile
from django.conf import settings
from django.utils import timezone

DEFAULT_PASSWORD = "testpass"  # noqa: S105


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = settings.AUTH_USER_MODEL

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.LazyAttribute(lambda user: f"{user.username}@example.com")
    password = factory.django.Password(DEFAULT_PASSWORD)


class ResearchProfileFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ResearchProfile

    user = factory.SubFactory(UserFactory)


class DonationProjectFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DonationProject

    owner = factory.SubFactory(ResearchProfileFactory)
    name = factory.Sequence(lambda n: f"Project {n}")
    slug = factory.Sequence(lambda n: f"project-{n}")
    contact_information = "Contact information"
    data_protection_statement = "Data protection statement"
    briefing_text = "Briefing text"
    debriefing_text = "Debriefing text"


class FileUploaderFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = FileUploader

    project = factory.SubFactory(DonationProjectFactory)
    name = factory.Sequence(lambda n: f"uploader-{n}")
    display_name = factory.SelfAttribute("name")


class DonationBlueprintFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DonationBlueprint

    project = factory.SubFactory(DonationProjectFactory)
    file_uploader = factory.SubFactory(
        FileUploaderFactory,
        project=factory.SelfAttribute("..project"),
    )
    name = factory.Sequence(lambda n: f"blueprint-{n}")
    display_name = factory.SelfAttribute("name")
    parser_config = factory.LazyFunction(lambda: JSONParserConfig().model_dump())
    expected_fields = '"date", "link"'


class ParticipantFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Participant

    project = factory.SubFactory(DonationProjectFactory)
    start_time = factory.LazyFunction(timezone.now)


class DataDonationFactory(factory.django.DjangoModelFactory):
    """Creates a donation whose ``data`` is encrypted on save, as in ddm.

    Pass ``blueprint=None`` for a donation that is not tied to a blueprint.
    """

    class Meta:
        model = DataDonation

    participant = factory.SubFactory(ParticipantFactory)
    project = factory.SelfAttribute("participant.project")
    blueprint = factory.SubFactory(
        DonationBlueprintFactory,
        project=factory.SelfAttribute("..project"),
    )
    consent = True
    data = factory.LazyFunction(list)
    data_extraction_state = DataDonation.DataExtractionState.DATA_EXTRACTED
