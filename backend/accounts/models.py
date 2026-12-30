"""Accounts, role profiles, sessions, OTPs, notifications, and audit logs."""

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    def create_user(self, email=None, mobile=None, password=None, role="family", name="User", **extra_fields):
        if not email and not mobile:
            raise ValueError("Provide either an email or mobile number.")
        email = self.normalize_email(email) if email else None
        user = self.model(email=email, mobile=mobile or None, role=role, name=name, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, name="Thanal Admin", **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("verified_status", "verified")
        extra_fields.setdefault("email_verified", True)
        return self.create_user(email=email, password=password, role="admin", name=name, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    ROLE_CHOICES = [
        ("family", "NRI Family"),
        ("senior", "Senior Citizen"),
        ("coordinator", "Care Coordinator"),
        ("student", "Student"),
        ("employer", "Employer / Organiser"),
        ("admin", "Admin"),
    ]
    VERIFIED_CHOICES = [
        ("pending", "Pending"),
        ("verified", "Verified"),
        ("rejected", "Rejected"),
    ]
    LANG_CHOICES = [("en", "English"), ("ml", "Malayalam")]

    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="family")
    name = models.CharField(max_length=150)
    email = models.EmailField(unique=True, null=True, blank=True)
    mobile = models.CharField(max_length=20, unique=True, null=True, blank=True)
    preferred_lang = models.CharField(max_length=5, choices=LANG_CHOICES, default="en")
    large_text = models.BooleanField(default=False)
    verified_status = models.CharField(max_length=20, choices=VERIFIED_CHOICES, default="pending")
    verification_note = models.TextField(blank=True, default="")
    email_verified = models.BooleanField(default=False)
    avatar_data = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.role})"


class SessionToken(models.Model):
    token_hash = models.CharField(max_length=64, primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sessions")
    created_at = models.DateTimeField(default=timezone.now)
    last_active_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()


class OtpCode(models.Model):
    PURPOSE_CHOICES = [("register", "Register"), ("login", "Login"), ("reset", "Reset")]

    target = models.CharField(max_length=180, db_index=True)
    purpose = models.CharField(max_length=20, choices=PURPOSE_CHOICES)
    code_hash = models.CharField(max_length=64)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    channel = models.CharField(max_length=10, default="email")
    attempts = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)


class SeniorProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True, related_name="senior_profile")
    elder_name = models.CharField(max_length=150)
    age = models.PositiveIntegerField(default=70)
    address = models.TextField(blank=True, default="")
    district = models.CharField(max_length=80, default="Thrissur")
    conditions = models.TextField(blank=True, default="")
    medicines = models.TextField(blank=True, default="")
    doctor_name = models.CharField(max_length=150, blank=True, default="")
    hospital = models.CharField(max_length=200, blank=True, default="")
    emergency_contact_name = models.CharField(max_length=150, blank=True, default="")
    emergency_contact_phone = models.CharField(max_length=40, blank=True, default="")
    emergency_contact_relation = models.CharField(max_length=60, blank=True, default="")
    preferred_lang = models.CharField(max_length=5, default="ml")


class FamilySeniorLink(models.Model):
    family = models.ForeignKey(User, on_delete=models.CASCADE, related_name="senior_links")
    senior = models.ForeignKey(User, on_delete=models.CASCADE, related_name="family_links")
    relation = models.CharField(max_length=60, default="Family member")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ("family", "senior")


class CoordinatorProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True, related_name="coordinator_profile")
    category = models.CharField(max_length=80, default="Retired Nurse")
    qualification = models.CharField(max_length=200, blank=True, default="")
    experience_years = models.PositiveIntegerField(default=0)
    services = models.JSONField(default=list)
    service_area = models.CharField(max_length=100, default="Thrissur")
    availability = models.JSONField(default=list)
    charges = models.JSONField(default=dict)
    bio = models.TextField(blank=True, default="")
    rating_avg = models.FloatField(default=0.0)
    rating_count = models.PositiveIntegerField(default=0)


class StudentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True, related_name="student_profile")
    age = models.PositiveIntegerField(default=20)
    college = models.CharField(max_length=200, blank=True, default="")
    college_id_no = models.CharField(max_length=80, blank=True, default="")
    course = models.CharField(max_length=150, blank=True, default="")
    year_of_study = models.CharField(max_length=40, blank=True, default="")
    free_slots = models.JSONField(default=list)
    available_days = models.JSONField(default=list)
    skills = models.JSONField(default=list)
    experience = models.TextField(blank=True, default="")
    preferred_locations = models.JSONField(default=list)
    guardian_name = models.CharField(max_length=150, blank=True, default="")
    guardian_phone = models.CharField(max_length=40, blank=True, default="")
    guardian_consent_ok = models.BooleanField(default=False)
    rating_avg = models.FloatField(default=0.0)
    rating_count = models.PositiveIntegerField(default=0)


class EmployerProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True, related_name="employer_profile")
    business_name = models.CharField(max_length=200)
    contact_person = models.CharField(max_length=150, blank=True, default="")
    business_type = models.CharField(max_length=120, default="Catering & Events")
    location = models.CharField(max_length=100, default="Thrissur")
    address = models.TextField(blank=True, default="")
    registration_no = models.CharField(max_length=120, blank=True, default="")
    rating_avg = models.FloatField(default=0.0)
    rating_count = models.PositiveIntegerField(default=0)


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    channel = models.CharField(max_length=20, default="app")
    title = models.CharField(max_length=200)
    body = models.TextField()
    category = models.CharField(max_length=40, default="general")
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)


class AuditLog(models.Model):
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=80)
    target_type = models.CharField(max_length=60, blank=True, default="")
    target_id = models.CharField(max_length=60, blank=True, default="")
    details = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
