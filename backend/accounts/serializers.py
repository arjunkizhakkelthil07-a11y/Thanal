"""Serializers and helper builders for accounts & profiles."""

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from .models import (
    AuditLog,
    CoordinatorProfile,
    EmployerProfile,
    FamilySeniorLink,
    Notification,
    SeniorProfile,
    StudentProfile,
    User,
)


def get_student_ewyl_days(student: User, include_scheduled: bool = False) -> int:
    """Count distinct working days for EWYL in the current year, excluding cancelled jobs."""
    from jobs.models import JobApplication

    year = timezone.now().year
    statuses = ("accepted", "in_progress", "completed", "paid") if include_scheduled else ("completed", "paid")
    return (
        JobApplication.objects.filter(
            student=student,
            status__in=statuses,
            job__job_date__year=year,
            job__ewyl_eligible=True,
        )
        .exclude(job__status="cancelled")
        .values("job__job_date")
        .distinct()
        .count()
    )


def get_student_ewyl_breakdown(student: User) -> dict:
    """Return completed vs scheduled distinct EWYL working days for the current year."""
    from jobs.models import JobApplication

    year = timezone.now().year
    base = JobApplication.objects.filter(
        student=student,
        job__job_date__year=year,
        job__ewyl_eligible=True,
    ).exclude(job__status="cancelled")
    completed_dates = set(base.filter(status__in=("completed", "paid")).values_list("job__job_date", flat=True))
    scheduled_dates = set(base.filter(status__in=("accepted", "in_progress")).values_list("job__job_date", flat=True)) - completed_dates
    return {
        "year": year,
        "days_completed": len(completed_dates),
        "days_scheduled": len(scheduled_dates),
        "days_committed": len(completed_dates | scheduled_dates),
        "limit": settings.THANAL_EWYL_ANNUAL_LIMIT,
    }


def serialize_user(user: User) -> dict:
    data = {
        "id": user.id,
        "role": user.role,
        "name": user.name,
        "email": user.email,
        "mobile": user.mobile,
        "preferred_lang": user.preferred_lang,
        "large_text": user.large_text,
        "verified_status": user.verified_status,
        "verification_note": user.verification_note,
        "email_verified": user.email_verified,
        "avatar_data": user.avatar_data,
        "created_at": user.created_at.isoformat(),
    }
    if user.role == "coordinator" and hasattr(user, "coordinator_profile"):
        p: CoordinatorProfile = user.coordinator_profile
        data["profile"] = {
            "category": p.category,
            "qualification": p.qualification,
            "experience_years": p.experience_years,
            "services": p.services,
            "service_area": p.service_area,
            "availability": p.availability,
            "charges": p.charges,
            "bio": p.bio,
            "rating_avg": p.rating_avg,
            "rating_count": p.rating_count,
        }
    elif user.role == "student" and hasattr(user, "student_profile"):
        p: StudentProfile = user.student_profile
        ewyl = get_student_ewyl_breakdown(user)
        data["profile"] = {
            "age": p.age,
            "college": p.college,
            "college_id_no": p.college_id_no,
            "course": p.course,
            "year_of_study": p.year_of_study,
            "free_slots": p.free_slots,
            "available_days": p.available_days,
            "skills": p.skills,
            "experience": p.experience,
            "preferred_locations": p.preferred_locations,
            "guardian_name": p.guardian_name,
            "guardian_phone": p.guardian_phone,
            "guardian_consent_ok": p.guardian_consent_ok,
            "rating_avg": p.rating_avg,
            "rating_count": p.rating_count,
            "ewyl_days_used": ewyl["days_completed"],
            "ewyl_days_scheduled": ewyl["days_scheduled"],
            "ewyl_limit": ewyl["limit"],
            "is_minor": p.age < 18,
        }
    elif user.role == "employer" and hasattr(user, "employer_profile"):
        p: EmployerProfile = user.employer_profile
        data["profile"] = {
            "business_name": p.business_name,
            "contact_person": p.contact_person,
            "business_type": p.business_type,
            "location": p.location,
            "address": p.address,
            "registration_no": p.registration_no,
            "rating_avg": p.rating_avg,
            "rating_count": p.rating_count,
        }
    elif user.role == "senior" and hasattr(user, "senior_profile"):
        p: SeniorProfile = user.senior_profile
        data["profile"] = {
            "user_id": p.user_id,
            "elder_name": p.elder_name,
            "age": p.age,
            "address": p.address,
            "district": p.district,
            "conditions": p.conditions,
            "medicines": p.medicines,
            "doctor_name": p.doctor_name,
            "hospital": p.hospital,
            "emergency_contact_name": p.emergency_contact_name,
            "emergency_contact_phone": p.emergency_contact_phone,
            "emergency_contact_relation": p.emergency_contact_relation,
            "preferred_lang": p.preferred_lang,
        }
    elif user.role == "family":
        links = FamilySeniorLink.objects.select_related("senior__senior_profile").filter(family=user)
        seniors = []
        for l in links:
            if hasattr(l.senior, "senior_profile"):
                sp = l.senior.senior_profile
                seniors.append({
                    "user_id": sp.user_id,
                    "elder_name": sp.elder_name,
                    "age": sp.age,
                    "address": sp.address,
                    "district": sp.district,
                    "conditions": sp.conditions,
                    "medicines": sp.medicines,
                    "doctor_name": sp.doctor_name,
                    "hospital": sp.hospital,
                    "emergency_contact_name": sp.emergency_contact_name,
                    "emergency_contact_phone": sp.emergency_contact_phone,
                    "emergency_contact_relation": sp.emergency_contact_relation,
                    "preferred_lang": sp.preferred_lang,
                    "relation": l.relation,
                })
        data["linked_seniors"] = seniors
    return data


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "channel", "title", "body", "category", "is_read", "created_at"]


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.name", default="System", read_only=True)
    actor_role = serializers.CharField(source="actor.role", default="", read_only=True)

    class Meta:
        model = AuditLog
        fields = ["id", "actor_name", "actor_role", "action", "target_type", "target_id", "details", "created_at"]
