import importlib
import uuid
from datetime import datetime, timedelta
from unittest.mock import patch

from ddm.participation.models import Participant
from ddm.participation.views import get_participation_session_id
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from digitalmeal.my_dm.statistics.models import (
    StatisticsRequest,
    StatisticsScope,
)
from digitalmeal.my_dm.statistics.tests.factories import (
    StatisticsRequestFactory,
    TikTokWatchHistoryStatisticsFactory,
)
from digitalmeal.my_dm.studies import urls as studies_urls
from digitalmeal.my_dm.studies.constants import (
    STUDIES_SESSION_KEY,
    TRAIL_KEY,
    DLULTrailSteps,
    PAPITrailSteps,
    StudiesURLShortcut,
)
from digitalmeal.my_dm.studies.exceptions import StudyProjectNotFoundError
from digitalmeal.my_dm.studies.sessions import StudyParticipationSession
from digitalmeal.my_dm.studies.tests.factories import StudyProjectFactory
from digitalmeal.my_dm.studies.views import (
    _REPORT_MAX_AGE,
    CheckDownloadAvailabilityView,
    DownloadUploadView,
    StudyDebriefingView,
    StudyQuestionnaireView,
    participant_can_access_report,
)
from digitalmeal.my_dm.userflow.constants import USERFLOW_SESSION_KEY
from digitalmeal.shared.portability.models import TikTokDataRequest
from digitalmeal.shared.portability.sessions import PortabilitySessionManager
from digitalmeal.shared.portability.tests.utils import get_request_with_session
from digitalmeal.shared.tests.factories import (
    DonationProjectFactory,
    ParticipantFactory,
)


def _set_study_session_via_client(client, **fields):
    """Persist a StudyParticipationSession into the test client's session."""
    session = client.session
    session[STUDIES_SESSION_KEY] = StudyParticipationSession(**fields).to_dict()
    session.save()


def _make_request_with_study_session(**session_fields):
    request = get_request_with_session()
    if session_fields:
        request.session[STUDIES_SESSION_KEY] = StudyParticipationSession(
            **session_fields
        ).to_dict()
        request.session.save()
    return request


class TestStudyEnrollView(TestCase):
    def setUp(self):
        self.url = reverse("mdm:userflow:studies:enroll")
        self.project = DonationProjectFactory()
        self.project_url_id = self.project.url_id
        self.study_project = StudyProjectFactory(project=self.project)

    # ---- routing / status -------------------------------------------------

    def test_returns_404_for_missing_project_id(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_returns_404_for_unknown_project_id(self):
        response = self.client.get(self.url, {"project_id": "does-not-exist"})

        self.assertEqual(response.status_code, 404)

    def test_redirects_to_connect_given_valid_project_id_related_to_papi(self):
        response = self.client.get(
            self.url,
            {"project_id": self.project_url_id, "method": "port-api"},
        )

        self.assertRedirects(
            response,
            reverse("mdm:userflow:studies:port_tt_connect"),
            fetch_redirect_response=False,
        )

    def test_redirects_to_dlul_given_valid_project_id_related_to_dlul(self):
        response = self.client.get(
            self.url,
            {"project_id": self.project_url_id, "method": "download-upload"},
        )

        self.assertRedirects(
            response,
            reverse("mdm:userflow:studies:download_upload"),
            fetch_redirect_response=False,
        )

    def test_defaults_to_portability_for_unknown_method(self):
        response = self.client.get(
            self.url,
            {"project_id": self.project_url_id, "method": "banana"},
        )

        self.assertRedirects(
            response,
            reverse("mdm:userflow:studies:port_tt_connect"),
            fetch_redirect_response=False,
        )

    def test_defaults_to_portability_when_method_is_missing(self):
        response = self.client.get(self.url, {"project_id": self.project_url_id})

        self.assertRedirects(
            response,
            reverse("mdm:userflow:studies:port_tt_connect"),
            fetch_redirect_response=False,
        )

    # ---- project registration (StudyProject vs. legacy setting) -----------

    def test_returns_404_for_existing_but_unregistered_project(self):
        self.study_project.delete()

        response = self.client.get(self.url, {"project_id": self.project_url_id})

        self.assertEqual(response.status_code, 404)

    # ---- session contents -------------------------------------------------

    def test_pins_session_to_project_url_id(self):
        before = timezone.now()
        self.client.get(
            self.url,
            {"project_id": self.project_url_id, "method": "port-api"},
        )
        after = timezone.now()

        stored = self.client.session[STUDIES_SESSION_KEY]
        self.assertEqual(stored["ddm_project_id"], self.project_url_id)
        self.assertEqual(stored["method"], "port-api")
        enroll_time = datetime.fromisoformat(stored["enroll_time"])
        self.assertGreaterEqual(enroll_time, before)
        self.assertLessEqual(enroll_time, after)

    def test_filters_session_url_parameters(self):
        self.client.get(
            self.url,
            {
                "project_id": self.project_url_id,
                "method": "port-api",
                "utm": "ok",
                "utm.source": "rejected_by_regex",
            },
        )

        stored = self.client.session[STUDIES_SESSION_KEY]
        # ``utm.source`` fails the key regex; the rest should survive.
        expected = {
            "project_id": self.project_url_id,
            "method": "port-api",
            "utm": "ok",
        }
        self.assertEqual(stored["url_parameters"], expected)

    def test_resets_prior_session_on_subsequent_enrollment(self):
        # First enrollment populates url_parameters with ``utm``.
        self.client.get(
            self.url,
            {"project_id": self.project_url_id, "utm": "first"},
        )
        # Second enrollment has no ``utm`` and should fully replace the session.
        self.client.get(self.url, {"project_id": self.project_url_id})

        stored = self.client.session[STUDIES_SESSION_KEY]
        self.assertEqual(stored["url_parameters"], {"project_id": self.project_url_id})

    def test_clears_stale_ddm_participation_session(self):
        ddm_session_id = get_participation_session_id(self.project)
        session = self.client.session
        session[ddm_session_id] = {"foo": "bar"}
        session.save()

        self.client.get(self.url, {"project_id": self.project_url_id})
        stored = self.client.session[ddm_session_id]

        self.assertNotIn("foo", stored)
        self.assertIn("participant_id", stored)

    def test_writes_url_param_and_method_onto_participant(self):
        self.client.get(
            self.url,
            {
                "project_id": self.project_url_id,
                "method": "port-api",
                "utm": "ok",
            },
        )

        ddm_session_id = get_participation_session_id(self.project)
        participant_id = self.client.session[ddm_session_id]["participant_id"]
        participant = Participant.objects.get(pk=participant_id)

        self.assertEqual(
            participant.url_parameter,
            {
                "project_id": self.project_url_id,
                "method": "port-api",
                "utm": "ok",
            },
        )
        self.assertEqual(participant.extra_data["method"], "port-api")
        self.assertEqual(DLULTrailSteps.ENROLLED, PAPITrailSteps.ENROLLED)
        self.assertIn(
            DLULTrailSteps.ENROLLED,
            participant.extra_data[TRAIL_KEY],
        )
        self.assertIsNotNone(
            participant.extra_data[TRAIL_KEY][DLULTrailSteps.ENROLLED],
        )

    def test_resets_stale_userflow_session(self):
        """Ensures that a re-enrolling browser doesn't carry a ``request_id``
        from an earlier donation into the new study (avoid misrouting).
        """

        session = self.client.session
        session[USERFLOW_SESSION_KEY] = {
            "statistics_requested": True,
            "request_id": str(uuid.uuid4()),
        }
        session.save()

        self.client.get(self.url, {"project_id": self.project_url_id})

        self.assertIsNone(
            self.client.session[USERFLOW_SESSION_KEY]["request_id"],
        )
        self.assertFalse(
            self.client.session[USERFLOW_SESSION_KEY]["statistics_requested"],
        )


class TestIncludeReminderMsg(TestCase):
    """Unit-level tests for ``CheckDownloadAvailabilityView.include_reminder_msg``.

    Built directly (no HTTP round trip through ``StudyParticipationMixin
    .setup()``).
    """

    def setUp(self):
        self.project = DonationProjectFactory()
        self.view = CheckDownloadAvailabilityView()
        # Short-circuits get_project_from_study_session()'s session/DB lookup.
        self.view.study_session_project = self.project

    def _set_port_session(self, open_id="some-open-id"):
        request = get_request_with_session()
        port_manager = PortabilitySessionManager.from_request(request)
        port_manager.update(tiktok_open_id=open_id)
        self.view.request = request
        self.view.port_session = port_manager

    def test_is_false_when_study_project_has_show_reminder_disabled(self):
        StudyProjectFactory(
            project=self.project,
            show_reminder=False,
            report_invite_link="https://example.com/invite",
        )

        self.assertFalse(self.view.include_reminder_msg())

    @patch(
        "digitalmeal.my_dm.studies.views.CheckDownloadAvailabilityView.get_data_request",
        return_value=TikTokDataRequest(
            open_id="some-open-id",
            request_id="some-request-id",
            issued_at=timezone.now() - timedelta(days=1),
        ),
    )
    @patch(
        "digitalmeal.my_dm.studies.views.StudyParticipationMixin.update_participant_trail",
        return_value=None,
    )
    def test_is_true_when_study_project_has_show_reminder_enabled(self, _mock, _mock2):  # noqa: PT019
        StudyProjectFactory(
            project=self.project,
            show_reminder=True,
            report_invite_link="https://example.com/invite",
        )
        self.view.request = "mock"

        self.assertTrue(self.view.include_reminder_msg())

    def test_is_false_when_no_matching_data_request(self):
        StudyProjectFactory(
            project=self.project,
            show_reminder=True,
            report_invite_link="https://example.com/invite",
        )
        self._set_port_session()

        self.assertFalse(self.view.include_reminder_msg())


class TestRequireStudySessionMixin(TestCase):
    """Exercises ``StudyParticipationMixin`` via ``DownloadUploadView``.

    The mixin is in ``DownloadUploadView``'s MRO, so hitting
    ``/study/dua/`` exercises it without needing a synthetic test view.
    """

    def setUp(self):
        self.url = reverse("mdm:userflow:studies:download_upload")
        self.project = DonationProjectFactory()

    def test_rejects_when_no_session(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_rejects_session_without_ddm_project_id(self):
        _set_study_session_via_client(self.client)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_accepts_session_with_ddm_project_id(self):
        _set_study_session_via_client(
            self.client,
            ddm_project_id=str(self.project.url_id),
        )

        response = self.client.get(self.url)

        self.assertNotEqual(response.status_code, 403)


class TestDownloadUploadView(TestCase):
    """Direct unit tests for the methods specific to `DownloadUploadView`."""

    def setUp(self):
        self.project = DonationProjectFactory()

    # ---- get_object ---------------------------------------------------

    def test_get_object_returns_pinned_project(self):
        request = _make_request_with_study_session(
            ddm_project_id=str(self.project.url_id),
        )

        view = DownloadUploadView()
        view.setup(request)
        result = view.get_object(request)

        self.assertEqual(result, self.project)

    def test_get_ddm_project_raises_when_pinned_project_deleted(self):
        request = _make_request_with_study_session(
            ddm_project_id="ghost-project-id",
        )

        with self.assertRaises(StudyProjectNotFoundError):
            view = DownloadUploadView()
            view.setup(request)
            view.get_object(request)

    # ---- update_participant_information -----------------------------------

    def _make_view_for_participant(self, request) -> DownloadUploadView:
        view = DownloadUploadView()
        view.participant = ParticipantFactory(project=self.project, extra_data={})
        view.request = request
        return view

    def test_update_participant_information_marks_trail_step(self):
        request = _make_request_with_study_session(
            ddm_project_id=str(self.project.url_id),
        )
        view = self._make_view_for_participant(request)

        view.update_participant_information(request)

        view.participant.refresh_from_db()
        trail = view.participant.extra_data[TRAIL_KEY]
        self.assertIn(DLULTrailSteps.INSTRUCTIONS, trail)
        self.assertIsNotNone(trail[DLULTrailSteps.INSTRUCTIONS])

    def test_update_participant_information_does_not_overwrite_existing_timestamp(self):
        """Re-visiting the page (refresh, back button) must not reset the
        original 'entered instructions' timestamp.
        """
        request = _make_request_with_study_session(
            ddm_project_id=str(self.project.url_id),
        )
        view = self._make_view_for_participant(request)

        view.update_participant_information(request)
        view.participant.refresh_from_db()
        first_timestamp = view.participant.extra_data[TRAIL_KEY][
            DLULTrailSteps.INSTRUCTIONS
        ]

        view.update_participant_information(request)
        view.participant.refresh_from_db()
        second_timestamp = view.participant.extra_data[TRAIL_KEY][
            DLULTrailSteps.INSTRUCTIONS
        ]

        self.assertEqual(first_timestamp, second_timestamp)


class TestStudyQuestionnaireView(TestCase):
    """Covers the studies-specific overrides on top of DDM's QuestionnaireView.

    Most of the heavy lifting (participant lookup, project resolution, current
    step) lives in DDM internals invoked by ``_initialize_values``. These
    tests patch ``_initialize_values`` so the overrides can be exercised
    without standing up a full DDM participation flow.
    """

    def setUp(self):
        self.url = reverse(StudiesURLShortcut.QUESTIONNAIRE)
        self.project = DonationProjectFactory()

    def _make_init_at_step(self, step_index: int):
        """Return a closure suitable for patching ``_initialize_values``.

        ``patch.object(cls, "method", bound_method)`` does not re-bind the
        descriptor, so a bound TestCase helper would silently swallow the
        view instance. A free function captured by closure avoids that.
        """
        project = self.project

        def _init(view_self, _request):
            view_self.object = project
            view_self.participant = ParticipantFactory(
                project=project,
                current_step=step_index,
            )
            view_self.current_step = step_index

        return _init

    def test_rejects_without_study_session(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_get_redirects_to_previous_step_when_step_mismatch(self):
        """If the participant's ``current_step`` is behind the questionnaire
        step, the view sends them to the earlier step (DL-UL in this case).
        """
        _set_study_session_via_client(
            self.client,
            ddm_project_id=str(self.project.url_id),
        )

        with patch.object(
            StudyQuestionnaireView,
            "_initialize_values",
            self._make_init_at_step(1),
        ):
            response = self.client.get(self.url)

        self.assertRedirects(
            response,
            reverse(StudiesURLShortcut.DONATION_DDM),
            fetch_redirect_response=False,
        )

    def test_get_skips_to_debriefing_when_q_config_is_empty(self):
        _set_study_session_via_client(
            self.client,
            ddm_project_id=str(self.project.url_id),
        )

        with (
            patch.object(
                StudyQuestionnaireView,
                "_initialize_values",
                self._make_init_at_step(2),
            ),
            patch.object(
                StudyQuestionnaireView,
                "get_context_data",
                return_value={"q_config": []},
            ),
            patch.object(StudyQuestionnaireView, "set_step_completed"),
        ):
            response = self.client.get(self.url)

        self.assertRedirects(
            response,
            reverse(StudiesURLShortcut.DEBRIEFING),
            fetch_redirect_response=False,
        )


class TestStudyDebriefingView(TestCase):
    """Covers the studies-specific overrides on top of DDM's DebriefingView."""

    def setUp(self):
        self.url = reverse(StudiesURLShortcut.DEBRIEFING)
        self.project = DonationProjectFactory()

    def test_rejects_without_study_session(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_get_renders_when_active_and_on_correct_step(self):
        _set_study_session_via_client(
            self.client,
            ddm_project_id=str(self.project.url_id),
        )

        def init_to_debriefing(view_self, _request):
            view_self.object = self.project
            view_self.participant = ParticipantFactory(
                project=self.project,
                current_step=3,
            )
            view_self.current_step = 3

        # Avoid DDM's ``get_context_data``/``extra_before_render`` poking at
        # real questionnaire/donation state.
        with (
            patch.object(
                StudyDebriefingView,
                "_initialize_values",
                init_to_debriefing,
            ),
            patch.object(
                StudyDebriefingView,
                "get_context_data",
                return_value={},
            ),
            patch.object(
                StudyDebriefingView,
                "update_participant_trail",
                return_value=None,
            ),
            patch.object(
                StudyDebriefingView,
                "extra_before_render",
                return_value=None,
            ),
        ):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "studies/debriefing.html")

    def test_get_marks_study_session_completed_after_render(self):
        """Rendering the debriefing flips ``study_session.completed`` to
        True so the portability routers stop sending subsequent traffic
        into the studies flow.
        """
        _set_study_session_via_client(
            self.client,
            ddm_project_id=str(self.project.url_id),
        )

        def init_to_debriefing(view_self, _request):
            view_self.object = self.project
            view_self.participant = ParticipantFactory(
                project=self.project,
                current_step=3,
            )
            view_self.current_step = 3

        with (
            patch.object(
                StudyDebriefingView,
                "_initialize_values",
                init_to_debriefing,
            ),
            patch.object(
                StudyDebriefingView,
                "get_context_data",
                return_value={},
            ),
            patch.object(
                StudyDebriefingView,
                "update_participant_trail",
                return_value=None,
            ),
            patch.object(
                StudyDebriefingView,
                "extra_before_render",
                return_value=None,
            ),
        ):
            self.client.get(self.url)

        self.assertTrue(
            self.client.session[STUDIES_SESSION_KEY]["completed"],
        )


class TestParticipantCanAccessReportHelper(TestCase):
    def setUp(self):
        self.project = DonationProjectFactory()
        self.participant = ParticipantFactory(project=self.project)

    def test_is_false_when_project_inactive(self):
        self.project.active = False
        self.project.save()

        result = participant_can_access_report(self.participant)

        self.assertFalse(result)

    def test_is_false_when_participation_older_than_max_age(self):
        # Push start_time just past the 4-week cap.
        self.participant.start_time = (
            timezone.now() - _REPORT_MAX_AGE - timedelta(seconds=1)
        )
        self.participant.save()

        result = participant_can_access_report(self.participant)

        self.assertFalse(result)

    def test_is_true_inside_the_max_age_window(self):
        self.participant.start_time = (
            timezone.now() - _REPORT_MAX_AGE + timedelta(minutes=1)
        )
        self.participant.save()

        result = participant_can_access_report(self.participant)

        self.assertTrue(result)


class TestStudyReportView(TestCase):
    def setUp(self):
        self.project = DonationProjectFactory()
        self.study_project = StudyProjectFactory(project=self.project)
        self.participant = ParticipantFactory(project=self.project)
        self.url = reverse(
            StudiesURLShortcut.REPORT,
            kwargs={"participant_id": self.participant.external_id},
        )

    def test_renders_for_active_recent_participation(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "studies/report/base.html")
        self.assertEqual(
            response.context["participant_id"],
            self.participant.external_id,
        )

    def test_does_not_require_session(self):
        # Fresh test client → no session.
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

    def test_404_when_participant_unknown(self):
        url = reverse(
            StudiesURLShortcut.REPORT,
            kwargs={"participant_id": "z" * 24},
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, 404)

    def test_404_when_project_has_no_study_project(self):
        self.study_project.delete()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_404_when_project_inactive(self):
        self.project.active = False
        self.project.save()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_404_when_participation_older_than_max_age(self):
        # Push start_time just past the 4-week cap.
        self.participant.start_time = (
            timezone.now() - _REPORT_MAX_AGE - timedelta(seconds=1)
        )
        self.participant.save()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_renders_just_inside_the_max_age_window(self):
        # One minute inside the 4-week window → still allowed.
        self.participant.start_time = (
            timezone.now() - _REPORT_MAX_AGE + timedelta(minutes=1)
        )
        self.participant.save()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

    # ---- invite link (StudyProject-backed) ---------------------------------

    def test_show_invite_link_false_by_default(self):
        """A ``StudyProject`` with default settings has the invite link off."""
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["show_invite_link"])
        self.assertEqual(response.context["invite_link"], "")

    def test_show_invite_link_reflects_linked_study_project(self):
        self.study_project.show_report_invite_link = True
        self.study_project.report_invite_link = "https://example.com/invite"
        self.study_project.save()

        response = self.client.get(self.url)

        self.assertTrue(response.context["show_invite_link"])
        self.assertEqual(response.context["invite_link"], "https://example.com/invite")


class TestStudyStatisticsView(TestCase):
    """Polled HTMX endpoint that drives the report-loading UX.

    Authenticated only via the ``participant_id`` URL slug; ignores the
    userflow session (study participants have none).
    """

    def setUp(self):
        self.project = DonationProjectFactory()
        self.study_project = StudyProjectFactory(project=self.project)
        self.participant = ParticipantFactory(project=self.project)
        # ``tiktok_statistics`` is not (yet) on ``StudiesURLShortcut``; using
        # the string form. If it gets added later, swap in the enum value.
        self.url = reverse(
            "mdm:userflow:studies:tiktok_statistics",
            kwargs={"participant_id": self.participant.external_id},
        )

    def test_requires_no_session(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertIn("HX-Redirect", response.headers)
        self.assertEqual(
            response.headers["HX-Redirect"],
            reverse(StudiesURLShortcut.REPORT_UNAVAILABLE),
        )

    def test_redirects_to_unavailable_when_project_has_no_study_project(self):
        """A participant whose project has no linked ``StudyProject``
        should be treated as unknown → HX-Redirect to report_unavailable.
        """
        self.study_project.delete()

        response = self.client.get(self.url)

        self.assertEqual(
            response.headers["HX-Redirect"],
            reverse(StudiesURLShortcut.REPORT_UNAVAILABLE),
        )

    def test_redirects_to_unavailable_for_unknown_participant_id(self):
        """``Participant.DoesNotExist`` must be caught and converted to an
        HX-Redirect rather than 500.
        """
        url = reverse(
            "mdm:userflow:studies:tiktok_statistics",
            kwargs={"participant_id": "z" * 24},
        )

        response = self.client.get(url)

        self.assertEqual(
            response.headers["HX-Redirect"],
            reverse(StudiesURLShortcut.REPORT_UNAVAILABLE),
        )

    def test_redirects_to_unavailable_on_failed_stats_request(self):
        TikTokWatchHistoryStatisticsFactory(
            request__participant=self.participant,
            request__status=StatisticsRequest.States.FAILED,
            scope=StatisticsScope.INTERVAL,
        )

        response = self.client.get(self.url)

        self.assertEqual(
            response.headers["HX-Redirect"],
            reverse(StudiesURLShortcut.REPORT_UNAVAILABLE),
        )

    def test_renders_when_stats_request_is_pending(self):
        """A PENDING request should render the template with no HX-Redirect."""
        TikTokWatchHistoryStatisticsFactory(
            request__participant=self.participant,
            request__status=StatisticsRequest.States.PENDING,
            scope=StatisticsScope.INTERVAL,
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("HX-Redirect", response.headers)
        self.assertFalse(response.context["statistics_ready"])

    def test_renders_when_stats_request_is_pending_with_no_stats_rows_yet(self):
        StatisticsRequestFactory.create_batch(
            2,
            participant=self.participant,
            status=StatisticsRequest.States.PENDING,
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("HX-Redirect", response.headers)
        self.assertFalse(response.context["statistics_ready"])

    def test_renders_when_full_scope_ready_but_interval_still_pending(self):
        TikTokWatchHistoryStatisticsFactory(
            request__participant=self.participant,
            request__status=StatisticsRequest.States.SUCCESS,
            scope=StatisticsScope.FULL,
        )
        StatisticsRequestFactory(
            participant=self.participant,
            status=StatisticsRequest.States.PENDING,
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("HX-Redirect", response.headers)
        self.assertFalse(response.context["statistics_ready"])

    def test_redirects_to_unavailable_when_stats_request_finished_without_interval_stats(  # noqa: E501
        self,
    ):
        TikTokWatchHistoryStatisticsFactory(
            request__participant=self.participant,
            request__status=StatisticsRequest.States.SUCCESS,
            scope=StatisticsScope.FULL,
        )
        StatisticsRequestFactory(
            participant=self.participant,
            status=StatisticsRequest.States.FAILED,
        )

        response = self.client.get(self.url)

        self.assertEqual(
            response.headers["HX-Redirect"],
            reverse(StudiesURLShortcut.REPORT_UNAVAILABLE),
        )

    def test_renders_when_a_stats_request_has_a_corrupted_public_id(self):
        """Regression test for a production incident"""
        pending_request = StatisticsRequestFactory(
            participant=self.participant,
            status=StatisticsRequest.States.PENDING,
        )
        # Django's UUIDField coerces/validates on every ORM write path
        # (including `.update()`), so the corrupted value seen in
        # production can only be reproduced via raw SQL - whatever wrote
        # it there must have gone around Django entirely.
        table = StatisticsRequest._meta.db_table
        with connection.cursor() as cursor:
            cursor.execute(
                f"UPDATE {table} SET public_id = %s WHERE id = %s",  # noqa: S608
                ["not-a-valid-uuid", pending_request.pk],
            )

        TikTokWatchHistoryStatisticsFactory(
            request__participant=self.participant,
            request__status=StatisticsRequest.States.SUCCESS,
            scope=StatisticsScope.INTERVAL,
            total_videos=3,
            videos_per_day=0.5,
        )

        with patch(
            "digitalmeal.my_dm.reports.views.tiktok.get_tiktok_video_metadata",
            return_value={},
        ):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("HX-Redirect", response.headers)
        self.assertTrue(response.context["statistics_ready"])

    @patch(
        "digitalmeal.my_dm.reports.views.tiktok.get_tiktok_video_metadata",
        return_value={},
    )
    def test_renders_no_activity_message_when_interval_has_no_data(self, _mock):  # noqa: PT019
        TikTokWatchHistoryStatisticsFactory(
            request__participant=self.participant,
            request__status=StatisticsRequest.States.SUCCESS,
            scope=StatisticsScope.INTERVAL,
            # All other fields deliberately left at their model defaults,
            # mirroring what the generator produces for an empty interval.
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["statistics_ready"])
        self.assertTrue(response.context["no_activity_in_report_period"])
        self.assertFalse(response.context["video_viewed_stats_available"])
        self.assertFalse(response.context["daily_routine_available"])
        self.assertFalse(response.context["usage_session_scrolling_available"])
        self.assertFalse(response.context["top_video_available"])
        self.assertFalse(response.context["peak_day_available"])
        self.assertFalse(response.context["usage_session_general_available"])
        self.assertContains(response, "keine TikTok-Aktivität gefunden")

    @patch(
        "digitalmeal.my_dm.reports.views.tiktok.get_tiktok_video_metadata",
        return_value={},
    )
    def test_sets_no_activity_flag_false_when_interval_has_data(self, _mock):  # noqa: PT019
        TikTokWatchHistoryStatisticsFactory(
            request__participant=self.participant,
            request__status=StatisticsRequest.States.SUCCESS,
            scope=StatisticsScope.INTERVAL,
            total_videos=42,
            videos_per_day=1.4,
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["no_activity_in_report_period"])
        self.assertTrue(response.context["video_viewed_stats_available"])
        self.assertNotContains(response, "keine TikTok-Aktivität gefunden")


# ---- smoke tests ----------------------------------------------------------


class TestStudiesModuleSmoke(TestCase):
    def test_views_module_imports(self):
        importlib.import_module("digitalmeal.my_dm.studies.views")

    def test_all_urls_resolve(self):
        for pattern in studies_urls.urlpatterns:
            name = f"mdm:userflow:studies:{pattern.name}"

            if pattern.name in ["report", "tiktok_statistics"]:
                reverse(name, kwargs={"participant_id": "test213"})
            else:
                reverse(name)
