"""Module 2 models: Student part-time job board & applications."""

from django.conf import settings
from django.db import models
from django.utils import timezone


class Job(models.Model):
    STATUS_CHOICES = [
        ("pending_verification", "Pending verification"),
        ("open", "Open"),
        ("filled", "Filled"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]

    employer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="posted_jobs")
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=80)
    description = models.TextField(blank=True, default="")
    job_date = models.DateField()
    start_time = models.CharField(max_length=10)
    end_time = models.CharField(max_length=10)
    time_slot = models.CharField(max_length=30)
    location = models.CharField(max_length=100)
    pay = models.PositiveIntegerField()
    workers_needed = models.PositiveIntegerField(default=1)
    skills = models.JSONField(default=list)
    ewyl_eligible = models.BooleanField(default=True)
    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default="open")
    created_at = models.DateTimeField(default=timezone.now)


class JobApplication(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("accepted", "Accepted"),
        ("rejected", "Rejected"),
        ("in_progress", "In progress"),
        ("completed", "Completed"),
        ("paid", "Paid"),
        ("withdrawn", "Withdrawn"),
    ]

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="applications")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="job_applications")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="accepted")
    student_note = models.TextField(blank=True, default="")
    employer_note = models.TextField(blank=True, default="")
    completed_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ("job", "student")


class StudentPayoutMethod(models.Model):
    """Student payout destination (Bank or UPI). Sensitive numbers are Fernet-encrypted."""

    METHOD_CHOICES = [
        ("bank", "Bank Account"),
        ("upi", "UPI"),
    ]
    VERIFICATION_CHOICES = [
        ("pending", "Pending"),
        ("verified", "Verified"),
        ("rejected", "Rejected"),
    ]

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="payout_methods")
    method_type = models.CharField(max_length=10, choices=METHOD_CHOICES)
    account_holder_name = models.CharField(max_length=150, blank=True, default="")
    account_number_encrypted = models.TextField(blank=True, default="")
    account_last4 = models.CharField(max_length=4, blank=True, default="")
    ifsc_code = models.CharField(max_length=11, blank=True, default="")
    upi_id = models.CharField(max_length=120, blank=True, default="")
    is_default = models.BooleanField(default=False)
    verification_status = models.CharField(max_length=20, choices=VERIFICATION_CHOICES, default="pending")
    verification_note = models.TextField(blank=True, default="")
    provider = models.CharField(max_length=40, default="demo")
    provider_ref = models.CharField(max_length=120, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        if self.method_type == "upi":
            return f"{self.student.name} – UPI ({self.upi_id})"
        return f"{self.student.name} – Bank (••••{self.account_last4})"
