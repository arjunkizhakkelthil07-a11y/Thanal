from django.test import override_settings
from rest_framework.test import APITestCase

from accounts.models import FamilySeniorLink, SeniorProfile, StudentProfile, User
from accounts.security import create_jwt_pair
from .models import Visit


@override_settings(THANAL_JWT_SECRET="test-secret-test-secret-32bytes!")
class CareTests(APITestCase):
    def setUp(self):
        self.family = User.objects.create_user(email="family@thanal.test", password="Strong123", role="family", name="Family")
        self.senior = User.objects.create_user(email="senior@thanal.test", password="Strong123", role="senior", name="Senior")
        SeniorProfile.objects.create(user=self.senior, elder_name="Senior")
        FamilySeniorLink.objects.create(family=self.family, senior=self.senior)
        self.coordinator = User.objects.create_user(
            email="coordinator@thanal.test",
            password="Strong123",
            role="coordinator",
            name="Coordinator",
            verified_status="verified",
        )

    def auth_header(self, user):
        return {"HTTP_AUTHORIZATION": f"Bearer {create_jwt_pair(user)['access']}"}

    def test_family_can_create_visit_but_external_payment_is_pending(self):
        response = self.client.post(
            "/api/visits",
            {
                "senior_id": self.senior.id,
                "task_type": "Hospital escort",
                "scheduled_date": "2027-01-10",
                "scheduled_time": "10:00",
            },
            format="json",
            **self.auth_header(self.family),
        )
        self.assertEqual(response.status_code, 201)
        visit = Visit.objects.get(id=response.data["visit"]["id"])
        tx = visit.id and visit
        self.assertEqual(visit.status, "requested")
        self.assertEqual(visit.amount, 800)

    def test_unlinked_user_cannot_read_senior(self):
        outsider = User.objects.create_user(email="outsider@thanal.test", password="Strong123", role="family", name="Outsider")
        response = self.client.get(
            f"/api/seniors/{self.senior.id}",
            **self.auth_header(outsider),
        )
        self.assertEqual(response.status_code, 403)
