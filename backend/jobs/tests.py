from datetime import date, timedelta

from django.test import override_settings
from rest_framework.test import APITestCase

from accounts.models import StudentProfile, User
from accounts.security import create_jwt_pair
from .models import Job, JobApplication


@override_settings(THANAL_JWT_SECRET="test-secret-test-secret-32bytes!", THANAL_PAYOUT_MODE="demo")
class JobTests(APITestCase):
    def setUp(self):
        self.employer = User.objects.create_user(
            email="employer@thanal.test",
            password="Strong123",
            role="employer",
            name="Employer",
            verified_status="verified",
        )
        self.student = User.objects.create_user(
            email="student@thanal.test",
            password="Strong123",
            role="student",
            name="Student",
            verified_status="verified",
        )
        self.profile = StudentProfile.objects.create(user=self.student, age=17)
        self.job = Job.objects.create(
            employer=self.employer,
            title="Stage Assistant",
            category="Stage decoration",
            job_date=date.today() + timedelta(days=7),
            start_time="09:00",
            end_time="12:00",
            time_slot="Morning",
            location="Thrissur",
            pay=500,
            status="open",
        )

    def auth_header(self, user):
        return {"HTTP_AUTHORIZATION": f"Bearer {create_jwt_pair(user)['access']}"}

    def test_under18_student_requires_guardian_consent(self):
        response = self.client.post(
            f"/api/jobs/{self.job.id}/accept",
            {},
            format="json",
            **self.auth_header(self.student),
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "guardian_consent_required")

    def test_employer_can_edit_and_delete_unbooked_job(self):
        edit = self.client.put(
            "/api/jobs",
            {"job_id": self.job.id, "title": "Updated Stage Assistant", "pay": 600},
            format="json",
            **self.auth_header(self.employer),
        )
        self.assertEqual(edit.status_code, 200)
        delete = self.client.delete(
            f"/api/jobs?job_id={self.job.id}",
            **self.auth_header(self.employer),
        )
        self.assertEqual(delete.status_code, 200)
        self.assertFalse(Job.objects.filter(id=self.job.id).exists())
