"""Module 1 models: Geriatric visits, visit logs, vitals, encrypted documents, escrow transactions, ratings."""

from django.conf import settings
from django.db import models
from django.utils import timezone


class Document(models.Model):
    REVIEW_CHOICES = [("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected")]

    owner_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="owned_documents")
    senior = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="senior_documents")
    visit_id = models.IntegerField(null=True, blank=True)
    category = models.CharField(max_length=80)
    title = models.CharField(max_length=200)
    orig_filename = models.CharField(max_length=200)
    mime_type = models.CharField(max_length=120, default="application/octet-stream")
    size_bytes = models.PositiveIntegerField(default=0)
    stored_name = models.CharField(max_length=120)
    sha256_plain = models.CharField(max_length=64)
    is_verification_doc = models.BooleanField(default=False)
    review_status = models.CharField(max_length=20, choices=REVIEW_CHOICES, default="pending")
    review_note = models.TextField(blank=True, default="")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="uploaded_documents")
    created_at = models.DateTimeField(default=timezone.now)


class Visit(models.Model):
    STATUS_CHOICES = [
        ("requested", "Requested"),
        ("accepted", "Accepted"),
        ("in_progress", "In progress"),
        ("completed", "Completed"),
        ("confirmed", "Confirmed"),
        ("disputed", "Disputed"),
        ("cancelled", "Cancelled"),
    ]

    senior = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="senior_visits")
    family = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="family_visits")
    coordinator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="coordinator_visits")
    task_type = models.CharField(max_length=80)
    scheduled_date = models.DateField()
    scheduled_time = models.CharField(max_length=20, default="10:00")
    instructions = models.TextField(blank=True, default="")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="requested")
    amount = models.PositiveIntegerField()
    expense_amount = models.PositiveIntegerField(default=0)
    visit_note = models.TextField(blank=True, default="")
    dispute_reason = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)


class VisitLog(models.Model):
    visit = models.ForeignKey(Visit, on_delete=models.CASCADE, related_name="logs")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    status = models.CharField(max_length=30)
    message = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)


class VitalReading(models.Model):
    senior = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="vitals")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    systolic = models.PositiveIntegerField()
    diastolic = models.PositiveIntegerField()
    sugar = models.PositiveIntegerField()
    sugar_type = models.CharField(max_length=20, default="fasting")
    pulse = models.PositiveIntegerField(null=True, blank=True)
    spo2 = models.PositiveIntegerField(null=True, blank=True)
    temperature = models.FloatField(null=True, blank=True)
    note = models.TextField(blank=True, default="")
    recorded_at = models.DateTimeField(default=timezone.now)


class Transaction(models.Model):
    REF_CHOICES = [("visit", "Visit"), ("job", "Job")]
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("processing", "Processing"),
        ("held", "Held"),
        ("released", "Released"),
        ("refunded", "Refunded"),
        ("paid", "Paid"),
        ("failed", "Failed"),
    ]

    ref_type = models.CharField(max_length=10, choices=REF_CHOICES)
    ref_id = models.PositiveIntegerField()
    payer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="outgoing_transactions")
    payee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="incoming_transactions")
    amount = models.PositiveIntegerField()
    method = models.CharField(max_length=20, default="UPI")
    upi_id = models.CharField(max_length=100, blank=True, default="")
    gateway_order_id = models.CharField(max_length=60)
    gateway_payment_id = models.CharField(max_length=60, blank=True, default="")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    description = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)


class Rating(models.Model):
    REF_CHOICES = [("visit", "Visit"), ("job", "Job")]

    ref_type = models.CharField(max_length=10, choices=REF_CHOICES)
    ref_id = models.PositiveIntegerField()
    from_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="given_ratings")
    to_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="received_ratings")
    stars = models.PositiveSmallIntegerField()
    review = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ("ref_type", "ref_id", "from_user", "to_user")
