from unittest.mock import patch

from django.test import override_settings
from rest_framework.test import APITestCase

from .models import StudentProfile, User
from .security import create_jwt_pair


@override_settings(THANAL_JWT_SECRET="test-secret-test-secret-32bytes!", THANAL_JWT_ACCESS_MINUTES=15, THANAL_JWT_REFRESH_DAYS=7)
class AuthenticationTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(email="admin@thanal.test", password="Strong123")
        self.student = User.objects.create_user(
            email="student@thanal.test",
            password="Strong123",
            role="student",
            name="Student",
            email_verified=True,
        )
        StudentProfile.objects.create(user=self.student, age=17)

    def auth_header(self, user):
        pair = create_jwt_pair(user)
        return {"HTTP_AUTHORIZATION": f"Bearer {pair['access']}"}

    def test_login_returns_jwt_pair(self):
        response = self.client.post(
            "/api/auth/login/step1",
            {"identifier": "student@thanal.test", "password": "Strong123"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["otp_required"])
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    def test_refresh_token_returns_new_pair(self):
        pair = create_jwt_pair(self.student)
        response = self.client.post(
            "/api/auth/refresh",
            {"refresh": pair["refresh"]},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)

    def test_admin_endpoint_rejects_student(self):
        response = self.client.get(
            "/api/admin/overview",
            **self.auth_header(self.student),
        )
        self.assertEqual(response.status_code, 403)

    def test_under18_profile_requires_guardian_consent(self):
        with patch.dict("os.environ", {"THANAL_DEV_OTP": "1"}):
            response = self.client.post(
                "/api/auth/register",
                {
                    "role": "student",
                    "name": "Minor Student",
                    "email": "minor@thanal.test",
                    "mobile": "9999999999",
                    "password": "Strong123",
                    "age": 17,
                    "guardian_consent_ok": False,
                },
                format="json",
            )
        self.assertEqual(response.status_code, 201)
        minor = User.objects.get(email="minor@thanal.test")
        self.assertFalse(minor.student_profile.guardian_consent_ok)
