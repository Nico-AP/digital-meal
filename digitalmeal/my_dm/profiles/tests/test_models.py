from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from digitalmeal.my_dm.profiles.models import MDMProfile

User = get_user_model()


class TestMDMProfile(TestCase):
    def setUp(self):
        self.test_email = "test@example.com"
        self.user = User.objects.create_user(
            email=self.test_email,
            username=self.test_email,
        )
        self.profile = MDMProfile.objects.create(user=self.user)

    def test_profile_activation(self):
        """Test that activating an already-activated profile doesn't break."""
        self.assertIsNone(self.profile.activated_at)

        self.profile.activate()
        activation_time = self.profile.activated_at

        # A second activation one hour later must keep the original timestamp.
        later = activation_time + timedelta(hours=1)
        with patch("digitalmeal.my_dm.profiles.models.timezone") as mock_timezone:
            mock_timezone.now.return_value = later
            self.profile.activate()
        self.assertEqual(activation_time, self.profile.activated_at)
