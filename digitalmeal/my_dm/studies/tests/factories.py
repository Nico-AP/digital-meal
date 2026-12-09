import factory

from digitalmeal.my_dm.studies.models import StudyProject
from digitalmeal.shared.tests.factories import DonationProjectFactory


class StudyProjectFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = StudyProject

    project = factory.SubFactory(DonationProjectFactory)
