from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from digitalmeal.shared.portability.constants import PortabilityContexts
from digitalmeal.shared.portability.models import (
    OAuthStateToken,
    TikTokAccessToken,
    TikTokDataRequest,
)
from digitalmeal.shared.portability.sessions import PortabilitySessionManager
from digitalmeal.shared.portability.tests.utils import get_request_with_session
from digitalmeal.shared.portability.views import (
    TikTokAuthView,
    TikTokCallbackView,
    TikTokCheckDownloadAvailabilityView,
)

User = get_user_model()


class TestTikTokAuthView(TestCase):
    def setUp(self):
        class TestView(TikTokAuthView):
            pass

        self.view = TestView()
        self.request = get_request_with_session()
        self.view.request = self.request
        self.view.port_session = PortabilitySessionManager.from_request(self.request)

    def test_auth_view_200(self):
        url = reverse("tiktok_auth")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

    @override_settings(
        TIKTOK_AUTH_URL="https://www.tiktok.com/auth/",
        TIKTOK_CLIENT_KEY="test-client-key-123",
        TIKTOK_REDIRECT_URL="https://www.some-url.com/callback/",
    )
    def test_build_auth_url(self):
        view = TikTokAuthView()
        view.state_token = "mock-state"

        auth_url = view.build_auth_url()
        parsed = urlparse(auth_url)
        params = parse_qs(parsed.query)

        self.assertEqual(
            parsed.scheme + "://" + parsed.netloc + parsed.path,
            "https://www.tiktok.com/auth/",
        )
        self.assertEqual(params["client_key"], ["test-client-key-123"])
        self.assertEqual(params["scope"], ["user.info.basic,portability.all.single"])
        self.assertEqual(params["redirect_uri"], ["https://www.some-url.com/callback/"])
        self.assertEqual(params["state"], ["mock-state"])
        self.assertEqual(params["response_type"], ["code"])

    def test_get_or_create_state_token_returns_existing_valid_token(self):
        token = OAuthStateToken.objects.create()
        self.view.port_session.update(state_token=token.token)

        retrieved_token = self.view.get_or_create_state_token(self.request)

        self.assertEqual(retrieved_token, token)

    def test_get_or_create_state_token_creates_token_when_none_exists(self):
        token = self.view.get_or_create_state_token(self.request)

        self.assertIsNotNone(token)
        self.assertTrue(OAuthStateToken.objects.filter(token=token.token).exists())

    def test_get_or_create_state_token_creates_new_token_when_existing_is_expired(self):
        token = OAuthStateToken.objects.create()
        token.created_at = timezone.now() - timedelta(days=1)
        token.save()
        self.view.port_session.update(state_token=token.token)

        new_token = self.view.get_or_create_state_token(self.request)

        self.assertNotEqual(new_token.token, token.token)

    def test_get_or_create_state_token_creates_new_token_when_existing_is_used(self):
        token = OAuthStateToken.objects.create()
        token.used = True
        token.save()
        self.view.port_session.update(state_token=token.token)

        new_token = self.view.get_or_create_state_token(self.request)

        self.assertNotEqual(new_token.token, token.token)

    def test_get_or_create_token_creates_new_when_current_token_from_different_context(
        self,
    ):
        token = OAuthStateToken.objects.create(context=PortabilityContexts.MY_DM)
        self.view.port_session.update(state_token=token.token)

        new_token = self.view.get_or_create_state_token(self.request)

        self.assertNotEqual(new_token.token, token.token)

    def test_get_or_create_token_when_current_token_from_same_context(self):
        token = OAuthStateToken.objects.create(context=PortabilityContexts.DM_EDU)
        self.view.port_session.update(
            state_token=token.token, context=PortabilityContexts.DM_EDU
        )

        retrieved_token = self.view.get_or_create_state_token(self.request)

        self.assertEqual(retrieved_token, token)


class TestTikTokCallbackView(TestCase):
    def setUp(self):
        class TestCallbackView(TikTokCallbackView):
            def get(self, request, *args, **kwargs):
                return HttpResponse("Success")

        self.view = TestCallbackView()
        self.request = get_request_with_session()

    @classmethod
    def setUpTestData(cls):
        state_token_obj = OAuthStateToken.objects.create()
        cls.state_token = state_token_obj.token

    def _setup_request_with_token(self, path="/callback/"):
        """Return a request with the state token stored in the portability session."""
        request = get_request_with_session(path)
        PortabilitySessionManager.from_request(request).update(
            state_token=self.state_token
        )
        return request

    @patch("digitalmeal.shared.portability.views.redirect_to_auth_view")
    def test_dispatch_missing_state_in_request_calls_redirect_to_auth(
        self, mock_redirect
    ):
        mock_redirect.return_value = HttpResponse()
        request = get_request_with_session("/callback/")
        self.view.request = request

        _ = self.view.dispatch(request)

        mock_redirect.assert_called_once_with(request)

    @patch("digitalmeal.shared.portability.views.redirect_to_failed_view")
    def test_dispatch_error_in_request_calls_redirect_to_failed(self, mock_redirect):
        mock_redirect.return_value = HttpResponse()

        url = f"/callback/?state={self.state_token}&error=some-error"
        request = self._setup_request_with_token(url)
        self.view.request = request
        self.view.port_session = PortabilitySessionManager.from_request(request)

        _ = self.view.dispatch(request)

        mock_redirect.assert_called_once_with(request)

    @patch("digitalmeal.shared.portability.views.redirect_to_auth_view")
    def test_dispatch_missing_code_in_request_calls_redirect_to_auth(
        self, mock_redirect
    ):
        mock_redirect.return_value = HttpResponse()

        url = f"/callback/?state={self.state_token}"
        request = self._setup_request_with_token(url)
        self.view.request = request
        self.view.port_session = PortabilitySessionManager.from_request(request)

        _ = self.view.dispatch(request)

        mock_redirect.assert_called_once_with(request)

    def test_dispatch_with_valid_request(self):
        url = f"/callback/?state={self.state_token}&code=some-code"
        request = self._setup_request_with_token(url)
        self.view.request = request
        self.view.port_session = PortabilitySessionManager.from_request(request)

        response = self.view.dispatch(request)

        self.assertEqual(response.status_code, 200)

    @patch(
        "digitalmeal.shared.portability.services.TikTokAccessTokenService.exchange_code_for_token"
    )
    def test_full_flow_happy_case(self, mock_token_exchange):
        mock_token_exchange.return_value = {
            "access_token": "test-token",
            "expires_in": 3600,
            "open_id": "test-open-id",
            "refresh_expires_in": 3600,
            "refresh_token": "test-refresh-token",
            "scope": "full",
            "token_type": "bearer",
        }

        # Initialize session and store state token via portability session
        self.client.get("/")
        session = self.client.session
        session[PortabilitySessionManager.SESSION_KEY] = {
            "context": "DM_EDU",
            "state_token": self.state_token,
            "tiktok_open_id": None,
        }
        session.save()

        url = reverse("tiktok_callback") + f"?state={self.state_token}&code=some-code"
        response = self.client.get(url)

        # Verify database
        self.assertTrue(
            TikTokAccessToken.objects.filter(open_id="test-open-id").exists()
        )
        # Verify session
        port_manager = PortabilitySessionManager(self.client.session)
        self.assertEqual(port_manager.get_tiktok_open_id(), "test-open-id")
        # Verify redirect
        self.assertRedirects(response, reverse("tiktok_await_data_download"))

    def test_verify_and_consume_state_token_with_valid_token(self):
        self.view.request = self.request
        self.view.port_session = PortabilitySessionManager.from_request(self.request)

        token = OAuthStateToken.objects.create()
        self.view.port_session.update(state_token=token.token)

        self.view.verify_and_consume_state_token(token.token)
        token.refresh_from_db()

        self.assertIsNone(self.view.port_session.get_token())
        self.assertTrue(token.used)

    def test_verify_and_consume_state_token_does_not_match(self):
        self.view.request = self.request
        self.view.port_session = PortabilitySessionManager.from_request(self.request)

        token = OAuthStateToken.objects.create()
        self.view.port_session.update(state_token=token.token)

        self.assertRaises(
            ValidationError, self.view.verify_and_consume_state_token, "wrong-token"
        )

    def test_verify_and_consume_state_token_inexistent_token(self):
        self.view.request = self.request
        self.view.port_session = PortabilitySessionManager.from_request(self.request)

        self.view.port_session.update(state_token="nonexistent-token")

        self.assertRaises(
            ValidationError,
            self.view.verify_and_consume_state_token,
            "nonexistent-token",
        )

    def test_verify_and_consume_state_token_expired_token(self):
        self.view.request = self.request
        self.view.port_session = PortabilitySessionManager.from_request(self.request)

        token = OAuthStateToken.objects.create()
        token.created_at = timezone.now() - timedelta(days=1)
        token.save()
        self.view.port_session.update(state_token=token.token)

        self.assertRaises(
            ValidationError, self.view.verify_and_consume_state_token, token.token
        )


class TestTikTokAwaitDownloadView(TestCase):
    def setUp(self):
        self.open_id = "test-open-id"
        self.access_token = TikTokAccessToken.objects.create(
            open_id=self.open_id,
            token="test-token",
            token_expiration_date=timezone.now() + timedelta(hours=1),
            refresh_token="refresh_token",
            refresh_token_expiration_date=timezone.now() + timedelta(hours=1),
            token_type="bearer",
        )

    def test_download_await_view_200(self):
        self.client.get("/")

        session = self.client.session
        session[PortabilitySessionManager.SESSION_KEY] = {
            "context": "DM_EDU",
            "state_token": None,
            "tiktok_open_id": self.open_id,
        }
        session.save()

        url = reverse("tiktok_auth")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)


class TestTikTokCheckDownloadAvailabilityView(TestCase):
    def setUp(self):
        self.request_id = 1234567890
        self.open_id = "test-open-id"
        self.access_token = TikTokAccessToken.objects.create(
            open_id=self.open_id,
            token="test-token",
            token_expiration_date=timezone.now() + timedelta(hours=1),
            refresh_token="refresh_token",
            refresh_token_expiration_date=timezone.now() + timedelta(hours=1),
            token_type="bearer",
        )

        self.request = get_request_with_session()
        port_manager = PortabilitySessionManager.from_request(self.request)
        port_manager.update(tiktok_open_id=self.open_id)

        self.view = TikTokCheckDownloadAvailabilityView()
        self.view.access_token = self.access_token
        self.view.request = self.request
        self.view.port_session = port_manager

        self.mock_poll_data = {
            "data": {
                "apply_time": 1703186989,
                "category_selection_list": [],
                "collect_time": None,
                "request_id": self.request_id,
                "status": "",
            },
            "error": {"code": "ok", "message": "", "log_id": "123"},
        }

    def create_data_request_in_db(self):
        return TikTokDataRequest.objects.create(
            request_id=self.request_id,
            open_id=self.open_id,
        )

    @patch(
        "digitalmeal.shared.portability.services.TikTokPortabilityAPIClient.poll_data_request_status"
    )
    @patch(
        "digitalmeal.shared.portability.services.TikTokPortabilityAPIClient.make_data_request"
    )
    def test_download_await_view_creates_data_request_if_none_exists(
        self,
        mock_request_response,
        mock_poll_response,
    ):
        mock_request_response.return_value = {
            "data": {"request_id": self.request_id},
            "error": {"code": "ok", "message": "", "log_id": "456"},
        }

        mock_data = self.mock_poll_data.copy()
        mock_data["data"]["status"] = "pending"
        mock_poll_response.return_value = mock_data

        self.assertEqual(
            TikTokDataRequest.objects.filter(request_id=self.request_id).count(), 0
        )

        _ = self.view.get_context_data()

        self.assertEqual(
            TikTokDataRequest.objects.filter(request_id=self.request_id).count(), 1
        )
        self.assertEqual(self.view.template_name, self.view.template_pending)

    @patch(
        "digitalmeal.shared.portability.services.TikTokPortabilityAPIClient.poll_data_request_status"
    )
    def test_download_await_view_with_request_status_pending(self, mock_poll_response):
        mock_data = self.mock_poll_data.copy()
        mock_data["data"]["status"] = "pending"
        mock_poll_response.return_value = mock_data

        data_request = self.create_data_request_in_db()
        _ = self.view.get_context_data()
        data_request.refresh_from_db()

        self.assertEqual(self.view.template_name, self.view.template_pending)
        self.assertEqual(data_request.status, "pending")

    @patch(
        "digitalmeal.shared.portability.services.TikTokPortabilityAPIClient.poll_data_request_status"
    )
    def test_download_await_view_with_request_status_downloading(
        self, mock_poll_response
    ):
        mock_data = self.mock_poll_data.copy()
        mock_data["data"]["status"] = "downloading"
        mock_poll_response.return_value = mock_data

        data_request = self.create_data_request_in_db()
        _ = self.view.get_context_data()
        data_request.refresh_from_db()

        self.assertEqual(self.view.template_name, self.view.template_success)
        self.assertEqual(data_request.status, "downloading")

    @patch(
        "digitalmeal.shared.portability.services.TikTokPortabilityAPIClient.poll_data_request_status"
    )
    def test_download_await_view_with_request_status_expired(self, mock_poll_response):
        mock_data = self.mock_poll_data.copy()
        mock_data["data"]["status"] = "expired"
        mock_poll_response.return_value = mock_data

        data_request = self.create_data_request_in_db()
        _ = self.view.get_context_data()
        data_request.refresh_from_db()

        self.assertEqual(self.view.template_name, self.view.template_expired)
        self.assertEqual(data_request.status, "expired")


class TestTikTokDisconnectView(TestCase):
    def setUp(self):
        self.open_id = "test-open-id"

    @patch("digitalmeal.shared.portability.views.redirect_to_auth_view")
    def test_view_deletes_open_id_in_session(self, mock_redirect):
        mock_redirect.return_value = HttpResponse()

        self.client.get("/")
        session = self.client.session
        session[PortabilitySessionManager.SESSION_KEY] = {
            "context": "DM_EDU",
            "state_token": None,
            "tiktok_open_id": self.open_id,
        }
        session.save()

        url = reverse("tiktok_disconnect")
        self.client.get(url)

        port_manager = PortabilitySessionManager(self.client.session)
        self.assertIsNone(port_manager.get_tiktok_open_id())
        mock_redirect.assert_called_once()

    @patch("digitalmeal.shared.portability.views.redirect_to_auth_view")
    def test_view_when_open_id_not_in_session(self, mock_redirect):
        mock_redirect.return_value = HttpResponse()

        url = reverse("tiktok_disconnect")
        self.client.get(url)

        port_manager = PortabilitySessionManager(self.client.session)
        self.assertIsNone(port_manager.get_tiktok_open_id())
        mock_redirect.assert_called_once()
