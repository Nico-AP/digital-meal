import factory

from digitalmeal.education.tool.models import (
    BaseModule,
    Classroom,
    InstructionFormats,
    SchoolLevels,
    SchoolSubjects,
    SubModule,
    Teacher,
)
from digitalmeal.shared.tests.factories import (
    DonationProjectFactory,
    ParticipantFactory,
    UserFactory,
)


class TeacherFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Teacher

    user = factory.SubFactory(UserFactory)
    name = "Muster"
    first_name = "Max"
    canton = "AG"


class BaseModuleFactory(factory.django.DjangoModelFactory):
    """Creates an active module linked to a ddm donation project.

    The module stores only the project's ``url_id``. Pass
    ``ddm_project=project`` to link an existing project, and set
    ``report_prefix`` to choose the platform (``"youtube"`` or ``"tiktok"``).
    """

    class Meta:
        model = BaseModule

    class Params:
        ddm_project = factory.SubFactory(DonationProjectFactory)

    name = factory.Sequence(lambda n: f"module-{n}")
    active = True
    ddm_project_id = factory.SelfAttribute("ddm_project.url_id")
    ddm_path = "https://127.0.0.1:8000/"
    report_prefix = "youtube"


class SubModuleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SubModule

    base_module = factory.SubFactory(BaseModuleFactory)
    name = factory.Sequence(lambda n: f"sub-module-{n}")
    description = "Description"
    materials_text = "Materials"
    url_parameter = factory.Sequence(lambda n: f"s{n}")
    active = True


class ClassroomFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Classroom

    owner = factory.SubFactory(UserFactory)
    name = factory.Sequence(lambda n: f"class-{n}")
    base_module = factory.SubFactory(BaseModuleFactory)
    school_level = SchoolLevels.PRIMARY
    school_year = 10
    subject = SchoolSubjects.LANGUAGE
    instruction_format = InstructionFormats.REGULAR


class ClassroomParticipantFactory(ParticipantFactory):
    """Creates a participant that belongs to ``classroom``.

    A participant counts towards a class when it takes part in the class
    module's donation project with the class's ``url_id`` as URL parameter.
    """

    class Params:
        classroom = factory.SubFactory(ClassroomFactory)

    project = factory.LazyAttribute(
        lambda participant: participant.classroom.get_related_donation_project()
    )
    url_parameter = factory.LazyAttribute(
        lambda participant: {"class": participant.classroom.url_id}
    )
