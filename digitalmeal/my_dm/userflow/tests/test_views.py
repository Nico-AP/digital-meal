from django.test import TestCase
from django.urls import reverse, reverse_lazy

from digitalmeal.my_dm.datadonation.constants import (
    TIKTOK_PROJECT_SLUG,
    DonationMethod,
)
from digitalmeal.my_dm.profiles.models import MDMProfile
from digitalmeal.my_dm.statistics.models import StatisticsRequest, StatisticsScope
from digitalmeal.my_dm.statistics.tests.factories import (
    StatisticsRequestFactory,
    TikTokWatchHistoryStatisticsFactory,
)
from digitalmeal.my_dm.studies.sessions import (
    StudyParticipationSession,
    StudyParticipationSessionManager,
)
from digitalmeal.my_dm.userflow.constants import USERFLOW_SESSION_KEY, URLShortcut
from digitalmeal.shared.tests.factories import (
    DonationProjectFactory,
    ParticipantFactory,
    UserFactory,
)


class TestLandingPageView(TestCase):
    def test_landing_page_is_accessible(self):
        response = self.client.get(reverse("mdm:userflow:landing_page"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "userflow/landing_page.html")


class TestOverviewView(TestCase):
    def setUp(self):
        self.url = reverse(URLShortcut.OVERVIEW)
        self.profile = MDMProfile.objects.create(user=UserFactory())

    def test_lists_only_own_finished_reports(self):
        own = TikTokWatchHistoryStatisticsFactory(
            request__profile=self.profile,
            request__status=StatisticsRequest.States.SUCCESS,
        ).request
        TikTokWatchHistoryStatisticsFactory(  # still pending
            request__profile=self.profile
        )
        TikTokWatchHistoryStatisticsFactory(  # full scope only
            request__profile=self.profile,
            request__status=StatisticsRequest.States.SUCCESS,
            scope=StatisticsScope.FULL,
        )
        TikTokWatchHistoryStatisticsFactory(  # of another user
            request__profile=MDMProfile.objects.create(user=UserFactory()),
            request__status=StatisticsRequest.States.SUCCESS,
        )
        self.client.force_login(self.profile.user)

        response = self.client.get(self.url)

        self.assertQuerySetEqual(response.context["requests"], [own])

    def test_redirects_when_logged_out(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 302)


class TestUserflowResumeView(TestCase):
    def setUp(self):
        self.profile = MDMProfile.objects.create(user=UserFactory())
        self.project = DonationProjectFactory(slug=TIKTOK_PROJECT_SLUG)
        self.stats_request = StatisticsRequestFactory(
            profile=self.profile,
            participant=ParticipantFactory(project=self.project),
        )
        self.client.force_login(self.profile.user)

    def resume_url(self, stats_request):
        return reverse(
            "mdm:userflow:resume", kwargs={"request_id": stats_request.public_id}
        )

    def test_resumes_own_request_in_donation_step(self):
        response = self.client.get(self.resume_url(self.stats_request))

        self.assertRedirects(
            response, reverse(URLShortcut.DONATION_DDM), fetch_redirect_response=False
        )
        self.assertEqual(
            self.client.session[f"project-{self.project.pk}"]["participant_id"],
            self.stats_request.participant.id,
        )
        self.assertEqual(
            self.client.session[USERFLOW_SESSION_KEY]["request_id"],
            str(self.stats_request.public_id),
        )

    def test_request_of_other_user_is_not_resumed(self):
        other_request = StatisticsRequestFactory(
            profile=MDMProfile.objects.create(user=UserFactory()),
            participant=ParticipantFactory(project=self.project),
        )

        response = self.client.get(self.resume_url(other_request))

        self.assertRedirects(
            response, reverse(URLShortcut.OVERVIEW), fetch_redirect_response=False
        )
        self.assertNotIn(USERFLOW_SESSION_KEY, self.client.session)

    def test_unknown_request_redirects_to_overview(self):
        url = self.resume_url(self.stats_request)
        self.stats_request.delete()

        response = self.client.get(url)

        self.assertRedirects(
            response, reverse(URLShortcut.OVERVIEW), fetch_redirect_response=False
        )

    def test_returns_404_without_tiktok_project(self):
        self.project.slug = "other"
        self.project.save()

        response = self.client.get(self.resume_url(self.stats_request))

        self.assertEqual(response.status_code, 404)


class TestUserflowResetView(TestCase):
    def setUp(self):
        self.profile = MDMProfile.objects.create(user=UserFactory())
        self.project = DonationProjectFactory(slug=TIKTOK_PROJECT_SLUG)
        self.stats_request = StatisticsRequestFactory(profile=self.profile)
        self.client.force_login(self.profile.user)
        self.url = reverse("mdm:userflow:reset")

    def test_clears_participant_and_statistics_request_from_session(self):
        session = self.client.session
        session[f"project-{self.project.pk}"] = {"participant_id": 1}
        session[USERFLOW_SESSION_KEY] = {
            "statistics_requested": True,
            "request_id": str(self.stats_request.public_id),
        }
        session.save()

        self.client.get(self.url)

        self.assertEqual(self.client.session[f"project-{self.project.pk}"], {})
        self.assertIsNone(self.client.session[USERFLOW_SESSION_KEY]["request_id"])

    def test_continues_with_chosen_donation_method(self):
        for query, target in [
            ("", URLShortcut.DONATION_DDM),
            (f"?method={DonationMethod.PORTABILITY}", URLShortcut.DONATION_PORTABILITY),
        ]:
            with self.subTest(query=query):
                response = self.client.get(self.url + query)

                self.assertRedirects(
                    response, reverse(target), fetch_redirect_response=False
                )


class TestPortabilityCallbackRouterView(TestCase):
    """Tests the post-OAuth routing between studies and datadonation flows."""

    def setUp(self):
        self.url = reverse_lazy("mdm:userflow:portability_callback_router")
        self.studies_target = reverse(
            "mdm:userflow:studies:port_tt_await_data",
        )
        self.datadonation_target = reverse(
            "mdm:userflow:datadonation:port_tt_await_data",
        )

    def _set_study_session(self, **fields) -> None:
        """Persist a StudyParticipationSession into the test client's session."""
        session = self.client.session
        session[StudyParticipationSessionManager.SESSION_KEY] = (
            StudyParticipationSession(**fields).to_dict()
        )
        session.save()

    def test_redirects_to_datadonation_when_no_study_session(self):
        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            self.datadonation_target,
            fetch_redirect_response=False,
        )

    def test_redirects_to_datadonation_when_study_session_has_no_project(self):
        # Mirrors the post-`reset()` state: dataclass exists with default-empty
        # fields. An empty dataclass is truthy, so the router must additionally
        # check `ddm_project_id` to avoid misrouting regular participants.
        self._set_study_session()

        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            self.datadonation_target,
            fetch_redirect_response=False,
        )

    def test_redirects_to_studies_when_study_session_pinned_to_project(self):
        self._set_study_session(ddm_project_id="some-project")

        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            self.studies_target,
            fetch_redirect_response=False,
        )

    def test_does_not_require_authentication(self):
        # Both downstream views enforce their own auth gates; the router
        # itself must remain unauthenticated so study participants (who never
        # log in) can pass through.
        self._set_study_session(ddm_project_id="some-project")

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 302)

    def test_falls_through_to_datadonation_when_study_completed(self):
        """Once ``study_session.completed`` is True (set by
        ``StudyDebriefingView`` after end-of-flow), any subsequent
        OAuth-callback traffic should route through the regular MDM
        flow rather than back into the studies flow.
        """
        self._set_study_session(
            ddm_project_id="some-project",
            completed=True,
        )

        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            self.datadonation_target,
            fetch_redirect_response=False,
        )


class TestPortabilityAuthRetryRouterView(TestCase):
    """Routes the ``redirect_to_auth_view`` fallback to the right entry view.

    Shape mirrors ``TestPortabilityCallbackRouterView`` — same study-session
    branch logic, different downstream targets (the portability connect /
    entry views rather than the await views).
    """

    def setUp(self):
        self.url = reverse_lazy("mdm:userflow:portability_auth_router")
        self.studies_target = reverse("mdm:userflow:studies:port_tt_connect")
        self.datadonation_target = reverse(
            "mdm:userflow:datadonation:port_tt_connect",
        )

    def _set_study_session(self, **fields) -> None:
        session = self.client.session
        session[StudyParticipationSessionManager.SESSION_KEY] = (
            StudyParticipationSession(**fields).to_dict()
        )
        session.save()

    def test_redirects_to_datadonation_when_no_study_session(self):
        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            self.datadonation_target,
            fetch_redirect_response=False,
        )

    def test_redirects_to_studies_when_study_session_pinned_to_project(self):
        self._set_study_session(ddm_project_id="some-project")

        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            self.studies_target,
            fetch_redirect_response=False,
        )

    def test_falls_through_to_datadonation_when_study_completed(self):
        """Same end-of-flow behaviour as the callback router: a
        ``completed`` study session means the participant should be
        treated as outside the studies flow.
        """
        self._set_study_session(
            ddm_project_id="some-project",
            completed=True,
        )

        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            self.datadonation_target,
            fetch_redirect_response=False,
        )


class TestPortabilityAbortRouterView(TestCase):
    url = reverse_lazy("mdm:userflow:portability_abort_router")

    def test_redirects_to_datadonation_without_study_flow(self):
        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            reverse("mdm:userflow:datadonation:port_tt_aborted"),
            fetch_redirect_response=False,
        )

    def test_redirects_to_studies_during_study_flow(self):
        session = self.client.session
        session[StudyParticipationSessionManager.SESSION_KEY] = (
            StudyParticipationSession(ddm_project_id="some-project").to_dict()
        )
        session.save()

        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            reverse("mdm:userflow:studies:port_tt_aborted"),
            fetch_redirect_response=False,
        )


class TestPortabilityFailedRouterView(TestCase):
    url = reverse_lazy("mdm:userflow:portability_failed_router")

    def test_redirects_to_datadonation_connect_without_study_flow(self):
        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            reverse("mdm:userflow:datadonation:port_tt_connect"),
            fetch_redirect_response=False,
        )

    def test_redirects_to_studies_during_study_flow(self):
        session = self.client.session
        session[StudyParticipationSessionManager.SESSION_KEY] = (
            StudyParticipationSession(ddm_project_id="some-project").to_dict()
        )
        session.save()

        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            reverse("mdm:userflow:studies:port_tt_failed"),
            fetch_redirect_response=False,
        )
