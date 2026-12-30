"""Module 2 views: Jobs, EWYL 90-day enforcement, under-18 guardian consent, schedule conflicts, UPI payouts, mutual ratings."""

import re
import secrets

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import AuditLog, Notification, StudentProfile, User
from accounts.permissions import IsAdminRole
from accounts.security import get_fernet
from accounts.serializers import get_student_ewyl_breakdown
from care.models import Rating, Transaction
from care.views import _recompute_rating
from .models import Job, JobApplication, StudentPayoutMethod
from .razorpayx import RazorpayXError, send_payout, verify_webhook_signature

IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
UPI_RE = re.compile(r"^[a-zA-Z0-9.\-_]{2,100}@[a-zA-Z]{2,64}$")
PROHIBITED_PAYMENT_KEYS = {
    "pin", "upi_pin", "atm_pin", "card_pin", "cvv", "cvc",
    "otp", "password", "bank_password", "card_number", "debit_card", "credit_card",
}


def _check_prohibited_fields(data) -> str | None:
    for key in data.keys():
        norm = str(key).strip().lower()
        if norm in PROHIBITED_PAYMENT_KEYS:
            return f"Security policy: never submit '{key}'. Thanal does not collect PINs, CVVs, OTPs, passwords, or raw card numbers."
    return None


def _serialize_payout_method(pm: StudentPayoutMethod) -> dict:
    return {
        "id": pm.id,
        "method_type": pm.method_type,
        "account_holder_name": pm.account_holder_name,
        "account_masked": f"••••{pm.account_last4}" if pm.account_last4 else "",
        "account_last4": pm.account_last4,
        "ifsc_code": pm.ifsc_code,
        "upi_id": pm.upi_id,
        "is_default": pm.is_default,
        "verification_status": pm.verification_status,
        "verification_note": pm.verification_note,
        "provider": pm.provider,
        "provider_ref": pm.provider_ref,
        "created_at": pm.created_at.isoformat(),
        "updated_at": pm.updated_at.isoformat(),
    }


def _build_payout_statuses(student: User, apps) -> list[dict]:
    """Combine job transactions (pending/processing/paid/failed) with completed unpaid jobs."""
    job_map = {a.job_id: a.job for a in apps}
    tx_rows = (
        Transaction.objects.select_related("payer__employer_profile")
        .filter(payee=student, ref_type="job")
        .order_by("-created_at", "-id")[:100]
    )
    items = []
    tx_job_ids = set()
    for t in tx_rows:
        if t.status in ("paid", "processing"):
            tx_job_ids.add(t.ref_id)
        j = job_map.get(t.ref_id)
        items.append({
            "id": f"tx-{t.id}",
            "job_id": t.ref_id,
            "job_title": j.title if j else t.description,
            "business_name": getattr(getattr(t.payer, "employer_profile", None), "business_name", "") or t.payer.name,
            "amount": t.amount,
            "status": t.status,
            "date": t.created_at.isoformat(),
            "reference": t.gateway_payment_id or t.gateway_order_id,
            "method": t.method,
            "is_demo": "[DEMO]" in (t.description or "") or settings.THANAL_PAYOUT_MODE == "demo",
        })
    for a in apps:
        if a.status == "completed" and a.job.status != "cancelled" and a.job_id not in tx_job_ids:
            ep = getattr(a.job.employer, "employer_profile", None)
            items.append({
                "id": f"app-{a.id}",
                "job_id": a.job_id,
                "job_title": a.job.title,
                "business_name": ep.business_name if ep else a.job.employer.name,
                "amount": a.job.pay,
                "status": "pending",
                "date": (a.completed_at or a.created_at).isoformat(),
                "reference": f"JOB-{a.job_id}-APP-{a.id}",
                "method": "Pending payout",
                "is_demo": settings.THANAL_PAYOUT_MODE == "demo",
            })
    return items


def _compute_slot(start_time: str) -> str:
    try:
        h = int((start_time or "09:00").split(":")[0])
    except Exception:
        return "Morning"
    if 5 <= h < 12:
        return "Morning"
    if 12 <= h < 16:
        return "Afternoon"
    if 16 <= h < 20:
        return "Evening"
    return "Night"


def _parse_hhmm(value: str, fallback: int = 0) -> int:
    try:
        parts = str(value or "").strip().split(":")
        h = int(parts[0])
        m = int(parts[1]) if len(parts) > 1 else 0
        return max(0, min(24 * 60, h * 60 + m))
    except Exception:
        return fallback


def _job_has_started(j: Job) -> bool:
    now_local = timezone.localtime(timezone.now())
    today = now_local.date()
    if j.job_date < today:
        return True
    if j.job_date > today:
        return False
    now_min = now_local.hour * 60 + now_local.minute
    return _parse_hhmm(j.start_time, 9 * 60) <= now_min


def _times_overlap(start_a: str, end_a: str, start_b: str, end_b: str) -> bool:
    sa = _parse_hhmm(start_a, 9 * 60)
    ea = _parse_hhmm(end_a, sa + 60)
    sb = _parse_hhmm(start_b, 9 * 60)
    eb = _parse_hhmm(end_b, sb + 60)
    if ea <= sa:
        ea = sa + 60
    if eb <= sb:
        eb = sb + 60
    return max(sa, sb) < min(ea, eb)


def _find_schedule_conflict(student: User, job: Job):
    """Return a conflicting active JobApplication on the same date & overlapping time, if any."""
    candidates = (
        JobApplication.objects.select_related("job")
        .filter(
            student=student,
            status__in=("accepted", "in_progress"),
            job__job_date=job.job_date,
        )
        .exclude(job_id=job.id)
        .exclude(job__status="cancelled")
    )
    for app in candidates:
        if _times_overlap(job.start_time, job.end_time, app.job.start_time, app.job.end_time):
            return app
    return None


def _notify_matching_students(job: Job) -> None:
    """Send in-app alerts to students whose preferred location or skills match a newly live job."""
    loc_lower = (job.location or "").lower()
    cat_lower = (job.category or "").lower()
    profiles = StudentProfile.objects.select_related("user").filter(user__is_active=True)
    to_create = []
    for sp in profiles:
        loc_match = any(loc_lower and (loc_lower in l.lower() or l.lower() in loc_lower) for l in (sp.preferred_locations or []))
        skill_match = any(cat_lower and (cat_lower in s.lower() or s.lower() in cat_lower) for s in (sp.skills or []))
        if loc_match or skill_match:
            to_create.append(
                Notification(
                    user=sp.user,
                    channel="app",
                    title=f"New matching job: {job.title}",
                    body=f"{job.location} · {job.job_date.isoformat()} ({job.start_time}–{job.end_time}) · ₹{job.pay}",
                    category="job",
                )
            )
    if to_create:
        Notification.objects.bulk_create(to_create[:100])


def _serialize_job(j: Job, viewer: User, active_apps_by_date: dict | None = None) -> dict:
    ep = getattr(j.employer, "employer_profile", None)
    all_apps = list(j.applications.select_related("student__student_profile").all())
    active_apps = [a for a in all_apps if a.status not in ("withdrawn", "rejected")]
    app_list = []
    my_app = None
    viewer_has_active_booking = False
    for a in all_apps:
        if a.status in ("withdrawn", "rejected") and a.student_id != viewer.id:
            continue
        sp = getattr(a.student, "student_profile", None)
        emp_rat = Rating.objects.filter(ref_type="job", ref_id=j.id, from_user=j.employer, to_user=a.student).first()
        ad = {
            "id": a.id,
            "job_id": j.id,
            "student_id": a.student_id,
            "student_name": a.student.name,
            "student_verified": a.student.verified_status,
            "college": sp.college if sp else "",
            "status": a.status,
            "employer_rating": {"stars": emp_rat.stars, "review": emp_rat.review} if emp_rat else None,
        }
        if viewer.role in ("employer", "admin") or a.student_id == viewer.id:
            ad["student_mobile"] = a.student.mobile or ""
        if a.student_id == viewer.id:
            my_app = ad
            if a.status in ("accepted", "in_progress", "completed", "paid"):
                viewer_has_active_booking = True
        if a.status not in ("withdrawn", "rejected"):
            app_list.append(ad)

    has_started = _job_has_started(j)
    conflict_title = ""
    if viewer.role == "student" and not viewer_has_active_booking and active_apps_by_date:
        for other_job in active_apps_by_date.get(j.job_date, ()):
            if other_job.id != j.id and _times_overlap(j.start_time, j.end_time, other_job.start_time, other_job.end_time):
                conflict_title = other_job.title
                break

    employer_info = {
        "id": j.employer.id,
        "business_name": ep.business_name if ep else j.employer.name,
        "verified_status": j.employer.verified_status,
        "rating_avg": ep.rating_avg if ep else 0,
        "rating_count": ep.rating_count if ep else 0,
    }
    if viewer.role == "admin" or viewer.id == j.employer_id or viewer_has_active_booking:
        employer_info["mobile"] = j.employer.mobile or ""

    return {
        "id": j.id,
        "employer_id": j.employer_id,
        "title": j.title,
        "category": j.category,
        "description": j.description,
        "job_date": j.job_date.isoformat(),
        "start_time": j.start_time,
        "end_time": j.end_time,
        "time_slot": j.time_slot,
        "location": j.location,
        "pay": j.pay,
        "workers_needed": j.workers_needed,
        "workers_accepted": len(active_apps),
        "skills": j.skills,
        "ewyl_eligible": j.ewyl_eligible,
        "status": j.status,
        "already_started": has_started,
        "is_full": len(active_apps) >= j.workers_needed,
        "conflict_with": conflict_title,
        "employer": employer_info,
        "applications": app_list if viewer.role in ("employer", "admin") else [],
        "my_application": my_app,
    }


def _eligible_open_jobs_qs():
    """Open jobs posted by verified employers that have not started yet."""
    today = timezone.localtime(timezone.now()).date()
    return (
        Job.objects.select_related("employer__employer_profile")
        .filter(status="open", employer__verified_status="verified", job_date__gte=today)
        .order_by("job_date", "start_time", "-id")
    )


class JobListCreateView(APIView):
    def get(self, request):
        u: User = request.user
        mine = request.query_params.get("mine") == "1"
        if mine and u.role == "employer":
            qs = Job.objects.select_related("employer__employer_profile").filter(employer=u).order_by("-id")
        elif u.role == "admin":
            qs = Job.objects.select_related("employer__employer_profile").all().order_by("-id")
        else:
            qs = _eligible_open_jobs_qs()

        loc = (request.query_params.get("location") or "").strip().lower()
        date_f = (request.query_params.get("date") or "").strip()
        slot_f = (request.query_params.get("time_slot") or "").strip().lower()
        cat_f = (request.query_params.get("category") or "").strip().lower()
        q = (request.query_params.get("q") or "").strip().lower()
        try:
            min_pay = max(0, int(request.query_params.get("min_pay") or 0))
        except (TypeError, ValueError):
            min_pay = 0

        sp = getattr(u, "student_profile", None) if u.role == "student" else None
        active_apps_by_date: dict = {}
        if u.role == "student":
            for a in (
                JobApplication.objects.select_related("job")
                .filter(student=u, status__in=("accepted", "in_progress"))
                .exclude(job__status="cancelled")
            ):
                active_apps_by_date.setdefault(a.job.job_date, []).append(a.job)

        out = []
        for j in qs:
            if not mine and u.role != "admin":
                if _job_has_started(j):
                    continue
                if loc and loc not in j.location.lower():
                    continue
                if date_f and j.job_date.isoformat() != date_f:
                    continue
                if slot_f and slot_f not in j.time_slot.lower():
                    continue
                if cat_f and cat_f not in j.category.lower():
                    continue
                if j.pay < min_pay:
                    continue
                emp_name = getattr(getattr(j.employer, "employer_profile", None), "business_name", "") or j.employer.name
                if q and q not in f"{j.title} {j.description} {j.category} {j.location} {emp_name}".lower():
                    continue
            jd = _serialize_job(j, u, active_apps_by_date)
            if sp:
                jd["matches_schedule"] = any(j.time_slot.lower() in s.lower() for s in (sp.free_slots or []))
                jd["matches_location"] = any(j.location.lower() in l.lower() or l.lower() in j.location.lower() for l in (sp.preferred_locations or []))
            out.append(jd)
        return Response({"jobs": out})

    def put(self, request):
        job_id = int(request.data.get("job_id") or request.query_params.get("job_id") or 0)
        if not job_id:
            return Response({"error": "job_id is required."}, status=400)
        j = Job.objects.filter(id=job_id).first()
        if not j:
            return Response({"error": "Job not found."}, status=404)
        if request.user.role != "admin" and j.employer_id != request.user.id:
            return Response({"error": "Forbidden."}, status=403)
        if j.status not in ("open", "pending_verification"):
            return Response({"error": "This job can no longer be edited."}, status=400)
        d = request.data
        if d.get("title"):
            j.title = str(d["title"]).strip()[:200]
        if d.get("category"):
            j.category = str(d["category"]).strip()[:80]
        if "description" in d:
            j.description = str(d["description"]).strip()
        if d.get("job_date"):
            j.job_date = d["job_date"]
        if d.get("start_time"):
            j.start_time = str(d["start_time"]).strip()[:10]
            j.time_slot = _compute_slot(j.start_time)
        if d.get("end_time"):
            j.end_time = str(d["end_time"]).strip()[:10]
        if d.get("location"):
            j.location = str(d["location"]).strip()[:100]
        if d.get("pay"):
            try:
                j.pay = max(1, int(d["pay"]))
            except (TypeError, ValueError):
                return Response({"error": "Pay must be a valid number."}, status=400)
        if d.get("workers_needed"):
            try:
                j.workers_needed = max(1, min(50, int(d["workers_needed"])))
            except (TypeError, ValueError):
                return Response({"error": "Workers needed must be a valid number."}, status=400)
        if "skills" in d and isinstance(d["skills"], list):
            j.skills = [str(x).strip() for x in d["skills"] if str(x).strip()][:20]
        j.save()
        return Response({"job": _serialize_job(j, request.user), "message": "Job updated."})

    def delete(self, request):
        job_id = int(request.query_params.get("job_id") or 0)
        j = Job.objects.filter(id=job_id).first()
        if not j:
            return Response({"error": "Job not found."}, status=404)
        if request.user.role != "admin" and j.employer_id != request.user.id:
            return Response({"error": "Forbidden."}, status=403)
        if j.applications.exclude(status__in=("withdrawn", "rejected")).exists():
            return Response({"error": "Jobs with active applications must be cancelled instead of deleted."}, status=400)
        j.delete()
        return Response({"ok": True, "message": "Job deleted."})

    def post(self, request):
        if request.user.role != "employer":
            return Response({"error": "Only employers can post jobs."}, status=403)
        d = request.data
        title = (d.get("title") or "").strip()
        try:
            pay = int(d.get("pay") or 0)
        except (TypeError, ValueError):
            pay = 0
        if len(title) < 3 or not d.get("job_date") or pay <= 0:
            return Response({"error": "Title, date, and positive pay are required."}, status=400)
        st = d.get("start_time") or "09:00"
        initial_status = "open" if request.user.verified_status == "verified" else "pending_verification"
        j = Job.objects.create(
            employer=request.user,
            title=title,
            category=d.get("category") or "Catering & serving",
            description=d.get("description") or "",
            job_date=d["job_date"],
            start_time=st,
            end_time=d.get("end_time") or "15:00",
            time_slot=_compute_slot(st),
            location=d.get("location") or "Thrissur",
            pay=pay,
            workers_needed=max(1, min(50, int(d.get("workers_needed") or 1))),
            skills=d.get("skills") or [d.get("category") or "Catering & serving"],
            status=initial_status,
        )
        if initial_status == "open":
            _notify_matching_students(j)
            msg = "Job posted and live!"
        else:
            msg = "Saved as Pending Verification until Admin approves your business."
        return Response({"job": _serialize_job(j, request.user), "message": msg}, status=201)


class MyApplicationsView(APIView):
    def get(self, request):
        if request.user.role != "student":
            return Response({"error": "Students only."}, status=403)

        student = request.user
        apps = (
            JobApplication.objects.select_related("job__employer__employer_profile")
            .filter(student=student)
            .order_by("-created_at", "-id")
        )
        out = []
        earnings_by_job = []
        total_applications = 0
        accepted_jobs = 0
        completed_jobs = 0
        total_earnings = 0
        pending_payments = 0

        for a in apps:
            j = a.job
            ep = getattr(j.employer, "employer_profile", None)
            emp_rat = Rating.objects.filter(ref_type="job", ref_id=j.id, from_user=j.employer, to_user=student).first()
            my_rat = Rating.objects.filter(ref_type="job", ref_id=j.id, from_user=student, to_user=j.employer).first()
            has_started = _job_has_started(j)
            is_cancelled = j.status == "cancelled"

            total_applications += 1
            if a.status in ("accepted", "in_progress") and not is_cancelled:
                accepted_jobs += 1
            if a.status in ("completed", "paid") and not is_cancelled:
                completed_jobs += 1
            if a.status == "paid":
                total_earnings += j.pay
            elif a.status == "completed" and not is_cancelled:
                pending_payments += j.pay

            if a.status in ("completed", "paid") and not is_cancelled:
                earnings_by_job.append({
                    "job_id": j.id,
                    "title": j.title,
                    "business_name": ep.business_name if ep else j.employer.name,
                    "job_date": j.job_date.isoformat(),
                    "amount": j.pay,
                    "status": a.status,
                    "ewyl_eligible": j.ewyl_eligible,
                    "paid_at": a.paid_at.isoformat() if a.paid_at else None,
                })

            can_see_contact = a.status in ("accepted", "in_progress", "completed", "paid")
            out.append({
                "id": a.id,
                "job_id": j.id,
                "title": j.title,
                "category": j.category,
                "description": j.description,
                "job_date": j.job_date.isoformat(),
                "start_time": j.start_time,
                "end_time": j.end_time,
                "time_slot": j.time_slot,
                "location": j.location,
                "pay": j.pay,
                "status": a.status,
                "job_status": j.status,
                "ewyl_eligible": j.ewyl_eligible,
                "business_name": ep.business_name if ep else j.employer.name,
                "employer_mobile": (j.employer.mobile or "") if can_see_contact else "",
                "student_note": a.student_note,
                "employer_note": a.employer_note,
                "created_at": a.created_at.isoformat(),
                "completed_at": a.completed_at.isoformat() if a.completed_at else None,
                "paid_at": a.paid_at.isoformat() if a.paid_at else None,
                "has_started": has_started,
                "can_withdraw": a.status in ("accepted", "pending") and not has_started and not is_cancelled,
                "can_rate": a.status in ("completed", "paid") and my_rat is None,
                "employer_rating": {"stars": emp_rat.stars, "review": emp_rat.review} if emp_rat else None,
                "my_rating": {"stars": my_rat.stars, "review": my_rat.review} if my_rat else None,
            })

        available_jobs_count = sum(1 for j in _eligible_open_jobs_qs() if not _job_has_started(j))
        ewyl = get_student_ewyl_breakdown(student)

        tx_rows = (
            Transaction.objects.select_related("payer__employer_profile")
            .filter(payee=student, ref_type="job")
            .order_by("-created_at", "-id")[:100]
        )
        job_titles = {a.job_id: a.job.title for a in apps}
        payments = [
            {
                "id": t.id,
                "job_id": t.ref_id,
                "job_title": job_titles.get(t.ref_id, t.description),
                "payer_name": getattr(getattr(t.payer, "employer_profile", None), "business_name", "") or t.payer.name,
                "amount": t.amount,
                "method": t.method,
                "upi_id": t.upi_id,
                "gateway_order_id": t.gateway_order_id,
                "gateway_payment_id": t.gateway_payment_id,
                "status": t.status,
                "description": t.description,
                "created_at": t.created_at.isoformat(),
            }
            for t in tx_rows
        ]

        ratings_qs = (
            Rating.objects.select_related("from_user__employer_profile")
            .filter(to_user=student, ref_type="job")
            .order_by("-created_at", "-id")
        )
        ratings_received = [
            {
                "id": r.id,
                "job_id": r.ref_id,
                "job_title": job_titles.get(r.ref_id, f"Job #{r.ref_id}"),
                "from_name": getattr(getattr(r.from_user, "employer_profile", None), "business_name", "") or r.from_user.name,
                "stars": r.stars,
                "review": r.review,
                "created_at": r.created_at.isoformat(),
            }
            for r in ratings_qs
        ]

        payout_methods_qs = StudentPayoutMethod.objects.filter(student=student)
        has_payout_method = payout_methods_qs.exists()
        has_verified_payout_method = payout_methods_qs.filter(verification_status="verified").exists()
        payout_statuses = _build_payout_statuses(student, apps)

        return Response({
            "applications": out,
            "stats": {
                "available_jobs": available_jobs_count,
                "total_applications": total_applications,
                "accepted_jobs": accepted_jobs,
                "completed_jobs": completed_jobs,
                "total_earnings": total_earnings,
                "pending_payments": pending_payments,
            },
            "ewyl": {
                **ewyl,
                "total_earned": total_earnings,
                "pending_amount": pending_payments,
                "earnings_by_job": earnings_by_job,
            },
            "payments": payments,
            "payout_statuses": payout_statuses,
            "has_payout_method": has_payout_method,
            "has_verified_payout_method": has_verified_payout_method,
            "payout_mode": settings.THANAL_PAYOUT_MODE,
            "ratings_received": ratings_received,
            # Backwards-compatible top-level keys
            "ewyl_days_used": ewyl["days_completed"],
            "ewyl_limit": ewyl["limit"],
            "total_earned": total_earnings,
        })


class JobAcceptView(APIView):
    def post(self, request, job_id: int):
        if request.user.role != "student":
            return Response({"error": "Students only."}, status=403)
        with transaction.atomic():
            j = Job.objects.select_for_update().select_related("employer").filter(id=job_id, status="open").first()
            if not j:
                return Response({"error": "Job is no longer open."}, status=400)
            if j.employer.verified_status != "verified":
                return Response({"error": "This employer is not yet verified."}, status=403)
            if _job_has_started(j):
                return Response({"error": "This job has already started or passed."}, status=400)

            sp = getattr(request.user, "student_profile", None)
            if sp and sp.age < 18 and not sp.guardian_consent_ok:
                return Response(
                    {"error": "Under-18 students require Admin-approved parent/guardian consent before accepting jobs.", "code": "guardian_consent_required"},
                    status=403,
                )

            existing = JobApplication.objects.filter(job=j, student=request.user).first()
            if existing and existing.status not in ("withdrawn",):
                return Response({"error": "You have already applied for this job."}, status=409)

            # Schedule conflict detection
            conflict = _find_schedule_conflict(request.user, j)
            if conflict:
                return Response(
                    {
                        "error": f"Schedule conflict: you already have '{conflict.job.title}' ({conflict.job.start_time}–{conflict.job.end_time}) on {j.job_date.isoformat()}.",
                        "code": "schedule_conflict",
                    },
                    status=409,
                )

            # EWYL 90-day annual limit check for eligible 18–25 students
            if sp and 18 <= sp.age <= 25 and j.ewyl_eligible:
                ewyl = get_student_ewyl_breakdown(request.user)
                already_counted = JobApplication.objects.filter(
                    student=request.user,
                    job__job_date=j.job_date,
                    job__ewyl_eligible=True,
                    status__in=("accepted", "in_progress", "completed", "paid"),
                ).exclude(job__status="cancelled").exists()
                if not already_counted and ewyl["days_committed"] >= ewyl["limit"]:
                    return Response({"error": f"EWYL annual limit ({ewyl['limit']} days) reached for {ewyl['year']}."}, status=400)

            active = JobApplication.objects.filter(job=j).exclude(status__in=("withdrawn", "rejected")).count()
            if active >= j.workers_needed:
                j.status = "filled"
                j.save(update_fields=["status"])
                return Response({"error": "All slots for this job are filled."}, status=400)

            note = str(request.data.get("note") or "").strip()[:500]
            if existing:
                existing.status = "accepted"
                existing.student_note = note
                existing.save(update_fields=["status", "student_note"])
            else:
                JobApplication.objects.create(job=j, student=request.user, status="accepted", student_note=note)

            if active + 1 >= j.workers_needed:
                j.status = "filled"
                j.save(update_fields=["status"])

            Notification.objects.create(
                user=j.employer,
                channel="app",
                title=f"New student booking: {j.title}",
                body=f"{request.user.name} accepted {j.title} on {j.job_date.isoformat()} ({j.start_time}–{j.end_time}).",
                category="job",
            )
            Notification.objects.create(
                user=request.user,
                channel="app",
                title=f"Job confirmed: {j.title}",
                body=f"Booked for {j.job_date.isoformat()} ({j.start_time}–{j.end_time}) at {j.location}. Pay: ₹{j.pay}.",
                category="job",
            )
        return Response({"ok": True, "message": "Job accepted! Employer notified."})


class JobWithdrawView(APIView):
    def post(self, request, job_id: int):
        if request.user.role != "student":
            return Response({"error": "Students only."}, status=403)
        app = (
            JobApplication.objects.select_related("job__employer")
            .filter(job_id=job_id, student=request.user, status__in=("accepted", "pending"))
            .first()
        )
        if not app:
            return Response({"error": "No withdrawable application found."}, status=400)
        if _job_has_started(app.job):
            return Response({"error": "Cannot withdraw after the job has started."}, status=400)
        app.status = "withdrawn"
        app.save(update_fields=["status"])
        Job.objects.filter(id=job_id, status="filled").update(status="open")
        Notification.objects.create(
            user=app.job.employer,
            channel="app",
            title=f"Student withdrew: {app.job.title}",
            body=f"{request.user.name} withdrew from {app.job.title} ({app.job.job_date.isoformat()}). Slot reopened.",
            category="job",
        )
        return Response({"ok": True, "message": "Application withdrawn and slot reopened."})


class ApplicationActionView(APIView):
    def post(self, request, app_id: int):
        app = (
            JobApplication.objects
            .select_for_update()
            .select_related("job", "student")
            .filter(id=app_id)
            .first()
        )
        if not app:
            return Response({"error": "Application not found."}, status=404)
        if request.user.role != "admin" and app.job.employer_id != request.user.id:
            return Response({"error": "Forbidden."}, status=403)
        if app.status == "withdrawn":
            return Response({"error": "Cannot update a withdrawn application."}, status=400)

        act = request.data.get("action")
        note = str(request.data.get("note") or "").strip()[:500]
        now = timezone.now()

        if act == "accept":
            app.status = "accepted"
            if note:
                app.employer_note = note
            app.save(update_fields=["status", "employer_note"])
            Notification.objects.create(
                user=app.student,
                channel="app",
                title=f"Application accepted: {app.job.title}",
                body=f"You are confirmed for {app.job.job_date.isoformat()} ({app.job.start_time}–{app.job.end_time}).",
                category="job",
            )
        elif act == "reject":
            app.status = "rejected"
            if note:
                app.employer_note = note
            app.save(update_fields=["status", "employer_note"])
            Notification.objects.create(
                user=app.student,
                channel="app",
                title=f"Application update: {app.job.title}",
                body=note or "The employer could not accept your application for this shift.",
                category="job",
            )
        elif act == "complete":
            if app.status == "paid":
                return Response({"error": "Application is already paid."}, status=400)
            app.status = "completed"
            app.completed_at = app.completed_at or now
            if note:
                app.employer_note = note
            app.save()
            Notification.objects.create(
                user=app.student,
                channel="app",
                title=f"Work completed: {app.job.title}",
                body=f"Your work was marked complete. Payment of ₹{app.job.pay} is now pending.",
                category="job",
            )
        elif act == "pay":
            if app.status == "paid":
                return Response({"error": "Payment has already been recorded for this application."}, status=409)

            if settings.THANAL_PAYOUT_MODE == "live":
                pm = (
                    StudentPayoutMethod.objects.filter(student=app.student, verification_status="verified")
                    .order_by("-is_default", "-id")
                    .first()
                )
                if not pm:
                    return Response(
                        {"error": "Student does not have a verified payout method configured yet."},
                        status=400,
                    )
                try:
                    rzp = send_payout(
                        pm=pm,
                        amount_inr=app.job.pay,
                        reference_id=f"job_{app.job_id}_app_{app.id}",
                        narration=f"Thanal Job #{app.job_id}",
                    )
                except RazorpayXError as exc:
                    Transaction.objects.create(
                        ref_type="job",
                        ref_id=app.job_id,
                        payer=app.job.employer,
                        payee=app.student,
                        amount=app.job.pay,
                        method="UPI" if pm.method_type == "upi" else "BANK",
                        upi_id=pm.upi_id if pm.method_type == "upi" else "",
                        gateway_order_id=f"ORD_{secrets.token_hex(5).upper()}",
                        gateway_payment_id="",
                        status="failed",
                        description=f"RazorpayX payout failed – {app.job.title}",
                    )
                    return Response({"error": str(exc)}, status=502)

                rzp_status = str(rzp.get("status") or "processing").lower()
                tx_status = "paid" if rzp_status == "processed" else ("failed" if rzp_status in ("failed", "rejected", "reversed", "cancelled") else "processing")
                if tx_status == "paid":
                    app.status = "paid"
                    app.completed_at = app.completed_at or now
                    app.paid_at = now
                    app.save()
                Transaction.objects.create(
                    ref_type="job",
                    ref_id=app.job_id,
                    payer=app.job.employer,
                    payee=app.student,
                    amount=app.job.pay,
                    method="UPI" if pm.method_type == "upi" else "BANK",
                    upi_id=pm.upi_id if pm.method_type == "upi" else "",
                    gateway_order_id=f"ORD_{secrets.token_hex(5).upper()}",
                    gateway_payment_id=rzp.get("id") or "",
                    status=tx_status,
                    description=f"RazorpayX payout – {app.job.title}",
                )
                Notification.objects.create(
                    user=app.student,
                    channel="app",
                    title=f"Payout {tx_status}: ₹{app.job.pay}",
                    body=f"RazorpayX payout reference {rzp.get('id', '')} for {app.job.title}.",
                    category="payment",
                )
                return Response({"ok": True, "mode": "live", "status": tx_status, "payout_id": rzp.get("id")})

            payout_st = str(request.data.get("status") or "paid").strip().lower()
            if payout_st not in ("processing", "paid", "failed"):
                return Response({"error": "Invalid payout status."}, status=400)
            pm = StudentPayoutMethod.objects.filter(student=app.student).order_by("-is_default", "-id").first()
            if payout_st == "paid":
                app.status = "paid"
                app.completed_at = app.completed_at or now
                app.paid_at = now
                if note:
                    app.employer_note = note
                app.save()
            elif note:
                app.employer_note = note
                app.save(update_fields=["employer_note"])
            demo_tag = "[DEMO] " if settings.THANAL_PAYOUT_MODE == "demo" else ""
            Transaction.objects.create(
                ref_type="job",
                ref_id=app.job_id,
                payer=app.job.employer,
                payee=app.student,
                amount=app.job.pay,
                method="UPI" if (request.data.get("upi_id") or (pm and pm.method_type == "upi")) else "BANK",
                upi_id=str(request.data.get("upi_id") or (pm.upi_id if pm and pm.method_type == "upi" else "")).strip()[:100],
                gateway_order_id=f"ORD_{secrets.token_hex(5).upper()}",
                gateway_payment_id=f"PAY_{secrets.token_hex(5).upper()}" if payout_st == "paid" else "",
                status=payout_st,
                description=f"{demo_tag}Student payout – {app.job.title}",
            )
            title_map = {
                "processing": f"Payment processing: ₹{app.job.pay}",
                "paid": f"Payment received: ₹{app.job.pay}" + (" (Demo)" if settings.THANAL_PAYOUT_MODE == "demo" else ""),
                "failed": f"Payment failed: ₹{app.job.pay}",
            }
            Notification.objects.create(
                user=app.student,
                channel="email" if payout_st == "paid" else "app",
                title=title_map[payout_st],
                body=f"{demo_tag}Status updated to {payout_st.title()} for {app.job.title}.",
                category="payment",
            )
            if payout_st == "paid" and not JobApplication.objects.filter(job=app.job, status__in=("pending", "accepted", "in_progress", "completed")).exists():
                app.job.status = "completed"
                app.job.save(update_fields=["status"])
        else:
            return Response({"error": "Invalid action."}, status=400)
        return Response({"ok": True})


class JobRateView(APIView):
    def post(self, request, job_id: int):
        j = Job.objects.filter(id=job_id).first()
        if not j:
            return Response({"error": "Job not found."}, status=404)
        try:
            stars = int(request.data.get("stars") or 0)
        except (TypeError, ValueError):
            stars = 0
        if not 1 <= stars <= 5:
            return Response({"error": "Stars must be 1–5."}, status=400)

        if request.user.role == "employer" and j.employer_id == request.user.id:
            sid = request.data.get("student_id")
            valid_app = JobApplication.objects.filter(job=j, student_id=sid, status__in=("completed", "paid")).first()
            if not valid_app:
                return Response({"error": "You can only rate students who completed this job."}, status=400)
            to_user = valid_app.student
        elif request.user.role == "student" and JobApplication.objects.filter(job=j, student=request.user, status__in=("completed", "paid")).exists():
            to_user = j.employer
        else:
            return Response({"error": "Forbidden."}, status=403)

        if Rating.objects.filter(ref_type="job", ref_id=j.id, from_user=request.user, to_user=to_user).exists():
            return Response({"error": "You have already submitted a review for this job."}, status=409)

        review_text = str(request.data.get("review") or "").strip()[:1000]
        Rating.objects.create(
            ref_type="job",
            ref_id=j.id,
            from_user=request.user,
            to_user=to_user,
            stars=stars,
            review=review_text,
        )
        _recompute_rating(to_user)
        Notification.objects.create(
            user=to_user,
            channel="app",
            title=f"New {stars}-star review on {j.title}",
            body=review_text or f"{request.user.name} rated you {stars}/5.",
            category="rating",
        )
        return Response({"ok": True, "message": "Review submitted. Thank you!"})


class AdminModerateJobView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def post(self, request, job_id: int):
        j = Job.objects.filter(id=job_id).first()
        if not j:
            return Response({"error": "Not found."}, status=404)
        act = request.data.get("action")
        if act == "approve":
            j.status = "open"
            j.save(update_fields=["status"])
            _notify_matching_students(j)
        elif act == "cancel":
            j.status = "cancelled"
            j.save(update_fields=["status"])
        else:
            return Response({"error": "Invalid action."}, status=400)
        AuditLog.objects.create(actor=request.user, action=f"JOB_{act.upper()}", target_type="job", target_id=str(j.id))
        return Response({"ok": True})


class StudentPayoutMethodListCreateView(APIView):
    """List or add payout destinations (Bank / UPI) for the authenticated student."""

    def get(self, request):
        if request.user.role != "student":
            return Response({"error": "Students only."}, status=403)
        methods = StudentPayoutMethod.objects.filter(student=request.user).order_by("-is_default", "-id")
        apps = JobApplication.objects.select_related("job__employer__employer_profile").filter(student=request.user)
        return Response({
            "payout_methods": [_serialize_payout_method(pm) for pm in methods],
            "payout_statuses": _build_payout_statuses(request.user, apps),
            "payout_mode": settings.THANAL_PAYOUT_MODE,
            "provider_label": "RazorpayX (Live)" if settings.THANAL_PAYOUT_MODE == "live" else "Demo Mode (no real money transferred)",
        })

    def post(self, request):
        if request.user.role != "student":
            return Response({"error": "Students only."}, status=403)
        prohibited = _check_prohibited_fields(request.data)
        if prohibited:
            return Response({"error": prohibited}, status=400)

        method_type = str(request.data.get("method_type") or "").strip().lower()
        if method_type not in ("bank", "upi"):
            return Response({"error": "Method type must be 'bank' or 'upi'."}, status=400)

        is_default = bool(request.data.get("is_default", False))
        if not StudentPayoutMethod.objects.filter(student=request.user).exists():
            is_default = True

        holder = str(request.data.get("account_holder_name") or "").strip()[:150]
        enc_acct = ""
        last4 = ""
        ifsc = ""
        upi = ""

        if method_type == "bank":
            acct_raw = re.sub(r"\s+", "", str(request.data.get("account_number") or ""))
            ifsc = str(request.data.get("ifsc_code") or "").strip().upper()
            if len(holder) < 2:
                return Response({"error": "Account holder name is required (min 2 characters)."}, status=400)
            if not acct_raw.isdigit() or not (9 <= len(acct_raw) <= 18):
                return Response({"error": "Account number must contain 9 to 18 digits."}, status=400)
            if not IFSC_RE.match(ifsc):
                return Response({"error": "Enter a valid 11-character IFSC code (e.g. SBIN0001234)."}, status=400)
            enc_acct = get_fernet().encrypt(acct_raw.encode("utf-8")).decode("ascii")
            last4 = acct_raw[-4:]
        else:
            upi = str(request.data.get("upi_id") or "").strip().lower()
            if not UPI_RE.match(upi):
                return Response({"error": "Enter a valid UPI ID (e.g. name@okaxis)."}, status=400)
            if not holder:
                holder = request.user.name

        with transaction.atomic():
            if is_default:
                StudentPayoutMethod.objects.filter(student=request.user, is_default=True).update(is_default=False)
            pm = StudentPayoutMethod.objects.create(
                student=request.user,
                method_type=method_type,
                account_holder_name=holder,
                account_number_encrypted=enc_acct,
                account_last4=last4,
                ifsc_code=ifsc,
                upi_id=upi,
                is_default=is_default,
                verification_status="pending",
                verification_note=(
                    "Pending verification. In Demo Mode, you can run demo verification below."
                    if settings.THANAL_PAYOUT_MODE == "demo"
                    else "Pending provider/admin verification before payouts are enabled."
                ),
                provider="razorpayx" if settings.THANAL_PAYOUT_MODE == "live" else "demo",
            )
            AuditLog.objects.create(
                actor=request.user,
                action="PAYOUT_METHOD_ADDED",
                target_type="payout_method",
                target_id=str(pm.id),
                details=f"Added {method_type} payout method",
            )
        return Response({"payout_method": _serialize_payout_method(pm), "message": "Payout method saved securely."}, status=201)


class StudentPayoutMethodDetailView(APIView):
    """Update or delete a student's own payout destination."""

    def put(self, request, pm_id: int):
        if request.user.role != "student":
            return Response({"error": "Students only."}, status=403)
        prohibited = _check_prohibited_fields(request.data)
        if prohibited:
            return Response({"error": prohibited}, status=400)
        pm = StudentPayoutMethod.objects.filter(id=pm_id, student=request.user).first()
        if not pm:
            return Response({"error": "Payout method not found."}, status=404)

        details_changed = False
        if "account_holder_name" in request.data:
            holder = str(request.data.get("account_holder_name") or "").strip()[:150]
            if pm.method_type == "bank" and len(holder) < 2:
                return Response({"error": "Account holder name is required (min 2 characters)."}, status=400)
            if holder != pm.account_holder_name:
                pm.account_holder_name = holder
                details_changed = True

        if pm.method_type == "bank":
            if request.data.get("account_number"):
                acct_raw = re.sub(r"\s+", "", str(request.data.get("account_number") or ""))
                if not acct_raw.isdigit() or not (9 <= len(acct_raw) <= 18):
                    return Response({"error": "Account number must contain 9 to 18 digits."}, status=400)
                pm.account_number_encrypted = get_fernet().encrypt(acct_raw.encode("utf-8")).decode("ascii")
                pm.account_last4 = acct_raw[-4:]
                details_changed = True
            if "ifsc_code" in request.data:
                ifsc = str(request.data.get("ifsc_code") or "").strip().upper()
                if not IFSC_RE.match(ifsc):
                    return Response({"error": "Enter a valid 11-character IFSC code (e.g. SBIN0001234)."}, status=400)
                if ifsc != pm.ifsc_code:
                    pm.ifsc_code = ifsc
                    details_changed = True
        else:
            if "upi_id" in request.data:
                upi = str(request.data.get("upi_id") or "").strip().lower()
                if not UPI_RE.match(upi):
                    return Response({"error": "Enter a valid UPI ID (e.g. name@okaxis)."}, status=400)
                if upi != pm.upi_id:
                    pm.upi_id = upi
                    details_changed = True

        with transaction.atomic():
            if request.data.get("is_default") is True:
                StudentPayoutMethod.objects.filter(student=request.user, is_default=True).exclude(id=pm.id).update(is_default=False)
                pm.is_default = True
            if details_changed:
                pm.verification_status = "pending"
                pm.provider_ref = ""
                pm.verification_note = "Details updated — re-verification required before payouts."
            pm.save()
            AuditLog.objects.create(
                actor=request.user,
                action="PAYOUT_METHOD_UPDATED",
                target_type="payout_method",
                target_id=str(pm.id),
            )
        return Response({"payout_method": _serialize_payout_method(pm), "message": "Payout method updated."})

    def delete(self, request, pm_id: int):
        if request.user.role != "student":
            return Response({"error": "Students only."}, status=403)
        pm = StudentPayoutMethod.objects.filter(id=pm_id, student=request.user).first()
        if not pm:
            return Response({"error": "Payout method not found."}, status=404)
        was_default = pm.is_default
        pm.delete()
        if was_default:
            nxt = StudentPayoutMethod.objects.filter(student=request.user).order_by("-id").first()
            if nxt:
                nxt.is_default = True
                nxt.save(update_fields=["is_default"])
        AuditLog.objects.create(
            actor=request.user,
            action="PAYOUT_METHOD_DELETED",
            target_type="payout_method",
            target_id=str(pm_id),
        )
        return Response({"ok": True, "message": "Payout method removed."})


class StudentPayoutMethodVerifyView(APIView):
    """Trigger verification (demo-only auto-verify when provider credentials are absent)."""

    def post(self, request, pm_id: int):
        if request.user.role != "student":
            return Response({"error": "Students only."}, status=403)
        pm = StudentPayoutMethod.objects.filter(id=pm_id, student=request.user).first()
        if not pm:
            return Response({"error": "Payout method not found."}, status=404)

        if settings.THANAL_PAYOUT_MODE == "demo":
            pm.verification_status = "verified"
            pm.provider = "demo"
            pm.provider_ref = f"DEMO_VER_{secrets.token_hex(4).upper()}"
            pm.verification_note = "Verified in Demo Mode only — no real bank/UPI check or payout occurred."
            pm.save(update_fields=["verification_status", "provider", "provider_ref", "verification_note", "updated_at"])
            Notification.objects.create(
                user=request.user,
                channel="app",
                title="Payout method verified (Demo Mode)",
                body="Your payout details are marked verified for testing in Demo Mode.",
                category="payment",
            )
            return Response({"payout_method": _serialize_payout_method(pm), "message": "Verified in Demo Mode (no real money check)."})

        pm.verification_status = "pending"
        pm.verification_note = "Verification request submitted for Admin/provider review."
        pm.save(update_fields=["verification_status", "verification_note", "updated_at"])
        return Response({"payout_method": _serialize_payout_method(pm), "message": "Verification requested. Pending provider/admin approval."})


class AdminVerifyPayoutMethodView(APIView):
    """Admin endpoint to approve or reject a student payout method."""

    permission_classes = [IsAuthenticated, IsAdminRole]

    def post(self, request, pm_id: int):
        pm = StudentPayoutMethod.objects.select_related("student").filter(id=pm_id).first()
        if not pm:
            return Response({"error": "Payout method not found."}, status=404)
        decision = str(request.data.get("decision") or "").strip().lower()
        note = str(request.data.get("note") or "").strip()[:400]
        if decision not in ("verified", "rejected", "pending"):
            return Response({"error": "Decision must be verified, rejected, or pending."}, status=400)
        pm.verification_status = decision
        pm.verification_note = note or f"Marked {decision} by Admin."
        pm.save(update_fields=["verification_status", "verification_note", "updated_at"])
        Notification.objects.create(
            user=pm.student,
            channel="app",
            title=f"Payout method {decision}",
            body=pm.verification_note,
            category="payment",
        )
        AuditLog.objects.create(actor=request.user, action=f"PAYOUT_METHOD_{decision.upper()}", target_type="payout_method", target_id=str(pm.id))
        return Response({"ok": True, "payout_method": _serialize_payout_method(pm)})


class RazorpayXWebhookView(APIView):
    """Receive RazorpayX payout status webhooks (signature-verified via HMAC-SHA256)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        sig = request.headers.get("X-Razorpay-Signature") or ""
        if not verify_webhook_signature(request.body, sig):
            return Response({"error": "Invalid webhook signature."}, status=400)

        event = str(request.data.get("event") or "").strip().lower()
        payout_entity = (request.data.get("payload") or {}).get("payout", {}).get("entity") or {}
        payout_id = str(payout_entity.get("id") or "").strip()
        if not payout_id:
            return Response({"ok": True, "ignored": True})

        tx = Transaction.objects.select_related("payee").filter(ref_type="job", gateway_payment_id=payout_id).first()
        if not tx:
            return Response({"ok": True, "ignored": True})

        if event == "payout.processed":
            tx.status = "paid"
            tx.save(update_fields=["status", "updated_at"])
            app = JobApplication.objects.filter(job_id=tx.ref_id, student=tx.payee).first()
            if app and app.status != "paid":
                now = timezone.now()
                app.status = "paid"
                app.completed_at = app.completed_at or now
                app.paid_at = now
                app.save(update_fields=["status", "completed_at", "paid_at"])
                if not JobApplication.objects.filter(job_id=tx.ref_id, status__in=("pending", "accepted", "in_progress", "completed")).exists():
                    Job.objects.filter(id=tx.ref_id).update(status="completed")
            if tx.payee:
                Notification.objects.create(
                    user=tx.payee,
                    channel="email",
                    title=f"Payment received: ₹{tx.amount}",
                    body=f"RazorpayX payout {payout_id} was processed successfully.",
                    category="payment",
                )
        elif event in ("payout.failed", "payout.reversed", "payout.rejected"):
            tx.status = "failed"
            tx.save(update_fields=["status", "updated_at"])
            if tx.payee:
                Notification.objects.create(
                    user=tx.payee,
                    channel="app",
                    title=f"Payment failed: ₹{tx.amount}",
                    body=f"RazorpayX payout {payout_id} failed ({event}). Please check your payout details.",
                    category="payment",
                )

        return Response({"ok": True})
