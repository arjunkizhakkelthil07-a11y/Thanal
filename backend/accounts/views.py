"""Authentication, profiles, notifications, and admin verification views."""

import hmac
import os
import jwt
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from care.models import Document, Transaction, Visit
from jobs.models import Job
from .models import (
    AuditLog,
    CoordinatorProfile,
    EmployerProfile,
    FamilySeniorLink,
    Notification,
    OtpCode,
    SeniorProfile,
    SessionToken,
    StudentProfile,
    User,
)
from .permissions import IsAdminRole
from .security import (
    create_jwt_pair,
    decode_jwt,
    generate_otp,
    generate_session_token,
    hash_otp,
    normalize_mobile,
    send_otp_email,
)
from .serializers import AuditLogSerializer, NotificationSerializer, serialize_user

TASK_DEFAULT_FEES = {
    "Hospital escort": 800,
    "Pharmacy refill": 300,
    "Bill payment": 250,
    "Post-discharge checkup": 600,
}

EWYL_REFERENCES = [
    {
        "id": 1,
        "title": "Careers360 (5 March 2020) – Earn while you learn scheme for students in Kerala",
        "summary": "Kerala Cabinet decision allowing students aged 18–25 to earn honoraria through part-time work up to 90 days/year.",
        "url": "https://news.careers360.com/earn-while-you-learn-scheme-for-students-in-kerala",
    },
    {
        "id": 2,
        "title": "The Hindu – Earn While You Learn from next year",
        "summary": "Guidelines for EWYL with Labour and Skills Department as nodal agency.",
        "url": "https://www.inkl.com/news/earn-while-you-learn-from-next-year",
    },
    {
        "id": 3,
        "title": "The Federal – Kerala govt gives nod to enable students take up part-time jobs during study",
        "summary": "Explains honorarium payments so students gain work experience and skills.",
        "url": "https://thefederal.com/news/kerala-govt-gives-nod-to-enable-students-take-up-part-time-jobs-during-study/",
    },
    {
        "id": 4,
        "title": "Onmanorama (8 Feb 2023) – Karmachari scheme",
        "summary": "Digital Workforce Management System under Kerala Knowledge Economy Mission.",
        "url": "https://www.onmanorama.com/career-and-campus/top-news/2023/02/08/karmachari-scheme-students-earn-while-learning-minister-r-bindu.html",
    },
    {
        "id": 5,
        "title": "Onmanorama (16 Mar 2025) – Munnar adventure tourism guides training",
        "summary": "EWYL skill training by KITTS and Kerala Adventure Tourism Promotion Society.",
        "url": "https://onmanorama.com/travel/travel-news/2025/03/16/munnar-adventure-tourism-guides-training.html",
    },
    {
        "id": 6,
        "title": "Digital University Kerala – Earn While You Learn (EWYL)",
        "summary": "Paid work opportunities building skills and financial self-reliance.",
        "url": "https://duk.ac.in/innovations/ewyl",
    },
    {
        "id": 7,
        "title": "ASAP Kerala – Earn while you Learn",
        "summary": "Industry-on-campus initiative run with Government Polytechnic Colleges.",
        "url": "https://asapkerala.gov.in/?p=693",
    },
]


def _find_user(identifier: str):
    ident = (identifier or "").strip()
    if not ident:
        return None
    if "@" in ident:
        return User.objects.filter(email__iexact=ident).first()
    return User.objects.filter(mobile=normalize_mobile(ident)).first()


def _create_session(user: User) -> str:
    raw, th = generate_session_token()
    now = timezone.now()
    SessionToken.objects.create(
        token_hash=th,
        user=user,
        created_at=now,
        last_active_at=now,
        expires_at=now + timedelta(seconds=settings.THANAL_SESSION_TIMEOUT_SECONDS),
    )
    return raw


def _create_auth_payload(user: User) -> dict:
    pair = create_jwt_pair(user)
    _create_session(user)
    return {
        "token": pair["access"],
        "access": pair["access"],
        "refresh": pair["refresh"],
        "access_expires_in": pair["access_expires_in"],
    }


def _issue_otp(target: str, purpose: str, user: User | None = None) -> str:
    code = generate_otp()
    OtpCode.objects.create(
        target=target.strip().lower(),
        purpose=purpose,
        code_hash=hash_otp(target, purpose, code),
        user=user,
        channel="email",
        expires_at=timezone.now() + timedelta(seconds=settings.THANAL_OTP_TTL_SECONDS),
    )
    if os.environ.get("THANAL_DEV_OTP") == "1":
        ok, err = True, ""
    else:
        ok, err = send_otp_email(target, purpose, code)
    if not ok:
        raise RuntimeError(err or f"Failed to send OTP to {target}.")
    if user:
        Notification.objects.create(
            user=user,
            channel="email",
            title=f"Thanal OTP sent ({purpose.title()})",
            body=f"A 6-digit verification code was sent to {target}.",
            category="security",
        )
    return code


def _verify_otp(target: str, purpose: str, code: str) -> OtpCode:
    norm = target.strip().lower()
    row = OtpCode.objects.filter(target=norm, purpose=purpose, used=False).order_by("-id").first()
    if not row:
        raise ValueError("No active OTP found. Please request a new OTP.")
    if row.expires_at < timezone.now():
        raise ValueError("OTP has expired. Please request a new code.")
    if row.attempts >= settings.THANAL_OTP_MAX_ATTEMPTS:
        raise ValueError("Too many invalid attempts. Please request a new OTP.")
    if not hmac.compare_digest(row.code_hash, hash_otp(norm, purpose, (code or "").strip())):
        row.attempts += 1
        row.save(update_fields=["attempts"])
        raise ValueError("Invalid OTP code. Please try again.")
    row.used = True
    row.save(update_fields=["used"])
    return row


class MetaView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            "app": "Thanal (തണൽ)",
            "task_fees": TASK_DEFAULT_FEES,
            "session_timeout_seconds": settings.THANAL_SESSION_TIMEOUT_SECONDS,
            "session_warn_seconds": settings.THANAL_SESSION_WARN_SECONDS,
            "ewyl_annual_limit": settings.THANAL_EWYL_ANNUAL_LIMIT,
            "references": EWYL_REFERENCES,
            "districts": [
                "Thrissur", "Ernakulam / Kochi", "Kochi", "Thiruvananthapuram",
                "Kozhikode", "Kottayam", "Alappuzha", "Palakkad", "Kannur",
                "Kollam", "Malappuram", "Pathanamthitta", "Idukki", "Wayanad", "Kasaragod",
            ],
            "job_categories": [
                "Catering & serving", "Poster distribution", "Stage decoration",
                "Lights & sound", "Event management", "Other",
            ],
            "time_slots": [
                "Morning (08:00–12:00)", "Afternoon (12:00–16:00)",
                "Evening (16:00–20:00)", "Night (20:00–23:00)", "Weekends",
            ],
            "email_otp_enabled": bool(os.environ.get("THANAL_SMTP_HOST", "").strip()),
        })


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        d = request.data
        role = (d.get("role") or "").strip()
        if role not in ("family", "senior", "coordinator", "student", "employer"):
            return Response({"error": "Invalid role."}, status=status.HTTP_400_BAD_REQUEST)
        name = (d.get("name") or "").strip()
        email = (d.get("email") or "").strip().lower()
        mobile = normalize_mobile(d.get("mobile") or "")
        password = d.get("password") or ""
        if len(name) < 2 or not email or len(password) < 6:
            return Response({"error": "Name, valid email, and 6+ char password are required."}, status=400)
        if User.objects.filter(email__iexact=email).exists():
            return Response({"error": "Email already registered."}, status=409)
        if mobile and User.objects.filter(mobile=mobile).exists():
            return Response({"error": "Mobile already registered."}, status=409)

        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    email=email,
                    mobile=mobile or None,
                    password=password,
                    role=role,
                    name=name,
                    preferred_lang="ml" if d.get("preferred_lang") == "ml" else "en",
                    large_text=bool(d.get("large_text") or role == "senior"),
                    verified_status="pending",
                    verification_note="Awaiting document verification by Admin",
                    email_verified=False,
                )
                if role == "senior":
                    SeniorProfile.objects.create(
                        user=user,
                        elder_name=name,
                        age=int(d.get("age") or 70),
                        address=d.get("address") or "",
                        district=d.get("district") or "Thrissur",
                        conditions=d.get("conditions") or "",
                        medicines=d.get("medicines") or "",
                        emergency_contact_phone=d.get("emergency_contact_phone") or "",
                        preferred_lang=user.preferred_lang,
                    )
                elif role == "coordinator":
                    CoordinatorProfile.objects.create(
                        user=user,
                        category=d.get("category") or "Retired Nurse",
                        qualification=d.get("qualification") or "",
                        experience_years=int(d.get("experience_years") or 0),
                        services=d.get("services") or list(TASK_DEFAULT_FEES.keys()),
                        service_area=d.get("service_area") or "Thrissur",
                        availability=d.get("availability") or ["Morning (08:00–12:00)"],
                        charges=TASK_DEFAULT_FEES,
                    )
                elif role == "student":
                    age = int(d.get("age") or 20)
                    guardian_consent = bool(d.get("guardian_consent_ok"))
                    StudentProfile.objects.create(
                        user=user,
                        age=age,
                        college=d.get("college") or "",
                        course=d.get("course") or "",
                        year_of_study=d.get("year_of_study") or "",
                        free_slots=d.get("free_slots") or ["Evening (16:00–20:00)", "Weekends"],
                        skills=d.get("skills") or ["Catering & serving"],
                        preferred_locations=d.get("preferred_locations") or ["Thrissur"],
                        guardian_name=d.get("guardian_name") or "",
                        guardian_phone=d.get("guardian_phone") or "",
                        guardian_consent_ok=(age >= 18) or guardian_consent,
                    )
                elif role == "employer":
                    EmployerProfile.objects.create(
                        user=user,
                        business_name=d.get("business_name") or name,
                        contact_person=name,
                        business_type=d.get("business_type") or "Catering & Events",
                        location=d.get("location") or "Thrissur",
                        registration_no=d.get("registration_no") or "",
                    )
                elif role == "family" and (d.get("elder_name") or "").strip():
                    elder_name = d["elder_name"].strip()
                    sen = User.objects.create_user(
                        email=None,
                        mobile=None,
                        password=generate_session_token()[0],
                        role="senior",
                        name=elder_name,
                        preferred_lang="ml",
                        large_text=True,
                        email_verified=True,
                    )
                    SeniorProfile.objects.create(
                        user=sen,
                        elder_name=elder_name,
                        age=int(d.get("elder_age") or 70),
                        district=d.get("elder_district") or "Thrissur",
                        emergency_contact_name=name,
                        emergency_contact_phone=mobile or email,
                    )
                    FamilySeniorLink.objects.create(family=user, senior=sen, relation=d.get("relation") or "Family")

                _issue_otp(email, "register", user=user)
                AuditLog.objects.create(actor=user, action="USER_REGISTERED", target_type="user", target_id=str(user.id))
                for adm in User.objects.filter(role="admin"):
                    Notification.objects.create(
                        user=adm,
                        channel="app",
                        title=f"New {role} registered",
                        body=f"{name} ({role}) signed up and is awaiting verification.",
                        category="verification",
                    )
        except RuntimeError as exc:
            return Response({"error": f"Failed to send OTP to {email}. Reason: {exc}", "code": "otp_delivery_failed"}, status=502)

        return Response({"user_id": user.id, "target": email, "channel": "email", "message": f"OTP sent via EMAIL to {email}."}, status=201)


class VerifyRegistrationOtpView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            otp = _verify_otp(request.data.get("target") or "", "register", request.data.get("otp") or "")
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)
        user = otp.user
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        auth = _create_auth_payload(user)
        return Response({**auth, "user": serialize_user(user), "session_timeout_seconds": settings.THANAL_SESSION_TIMEOUT_SECONDS})


class ResendOtpView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        target = (request.data.get("target") or "").strip()
        purpose = (request.data.get("purpose") or "register").strip().lower()
        user = _find_user(target)
        if not user or not user.email:
            return Response({"error": "No account email found for that target."}, status=404)
        try:
            _issue_otp(user.email, purpose, user=user)
        except RuntimeError as exc:
            return Response({"error": f"Failed to send OTP. Reason: {exc}"}, status=502)
        return Response({"target": user.email, "channel": "email", "message": f"Fresh OTP sent to {user.email}."})


class LoginStep1View(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        user = _find_user(request.data.get("identifier") or "")
        password = request.data.get("password") or ""
        if not user or not user.is_active or not user.check_password(password):
            return Response({"error": "Invalid email/mobile or password."}, status=401)
        if user.email_verified:
            auth = _create_auth_payload(user)
            return Response({
                "otp_required": False,
                **auth,
                "user": serialize_user(user),
                "session_timeout_seconds": settings.THANAL_SESSION_TIMEOUT_SECONDS,
                "session_warn_seconds": settings.THANAL_SESSION_WARN_SECONDS,
            })
        if not user.email:
            return Response({"error": "No email configured for OTP verification."}, status=400)
        try:
            _issue_otp(user.email, "login", user=user)
        except RuntimeError as exc:
            return Response({"error": f"Failed to send OTP. Reason: {exc}"}, status=502)
        return Response({"otp_required": True, "target": user.email, "channel": "email", "message": f"One-time OTP sent to {user.email}."})


class LoginVerifyView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            otp = _verify_otp(request.data.get("target") or "", "login", request.data.get("otp") or "")
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)
        user = otp.user
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        auth = _create_auth_payload(user)
        return Response({
            **auth,
            "user": serialize_user(user),
            "session_timeout_seconds": settings.THANAL_SESSION_TIMEOUT_SECONDS,
            "session_warn_seconds": settings.THANAL_SESSION_WARN_SECONDS,
        })


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        user = _find_user(request.data.get("identifier") or "")
        if not user or not user.email:
            return Response({"error": "No account email found."}, status=404)
        try:
            _issue_otp(user.email, "reset", user=user)
        except RuntimeError as exc:
            return Response({"error": f"Failed to send OTP. Reason: {exc}"}, status=502)
        return Response({"target": user.email, "channel": "email", "message": f"Password reset OTP sent to {user.email}."})


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        new_pw = request.data.get("new_password") or ""
        if len(new_pw) < 6:
            return Response({"error": "New password must be at least 6 characters."}, status=400)
        try:
            otp = _verify_otp(request.data.get("target") or "", "reset", request.data.get("otp") or "")
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)
        user = otp.user
        user.set_password(new_pw)
        user.save(update_fields=["password"])
        SessionToken.objects.filter(user=user).delete()
        return Response({"ok": True, "message": "Password updated. You can now sign in."})


class ChangePasswordView(APIView):
    """Authenticated password change for logged-in users."""

    def post(self, request):
        u: User = request.user
        cur_pw = request.data.get("current_password") or ""
        new_pw = request.data.get("new_password") or ""
        if not u.check_password(cur_pw):
            return Response({"error": "Current password is incorrect."}, status=400)
        if len(new_pw) < 6:
            return Response({"error": "New password must be at least 6 characters."}, status=400)
        if cur_pw == new_pw:
            return Response({"error": "New password must be different from the current password."}, status=400)
        u.set_password(new_pw)
        u.save(update_fields=["password"])
        AuditLog.objects.create(actor=u, action="PASSWORD_CHANGED", target_type="user", target_id=str(u.id))
        return Response({"ok": True, "message": "Password changed successfully."})


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if request.auth:
            request.auth.delete()
        return Response({"ok": True})


class MeView(APIView):
    def get(self, request):
        return Response({
            "user": serialize_user(request.user),
            "session_timeout_seconds": settings.THANAL_SESSION_TIMEOUT_SECONDS,
            "session_warn_seconds": settings.THANAL_SESSION_WARN_SECONDS,
        })


class KeepAliveView(APIView):
    def post(self, request):
        return Response({"ok": True, "timeout_seconds": settings.THANAL_SESSION_TIMEOUT_SECONDS})


class RefreshTokenView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        refresh = str(request.data.get("refresh") or "")
        if not refresh:
            return Response({"error": "Refresh token is required."}, status=400)
        try:
            payload = decode_jwt(refresh, "refresh")
            user = User.objects.filter(id=int(payload["sub"]), is_active=True).first()
            if not user:
                return Response({"error": "User unavailable."}, status=401)
        except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
            return Response({"error": "Invalid or expired refresh token."}, status=401)
        pair = create_jwt_pair(user)
        return Response({
            "token": pair["access"],
            "access": pair["access"],
            "refresh": pair["refresh"],
            "access_expires_in": pair["access_expires_in"],
            "user": serialize_user(user),
        })


class ProfileView(APIView):
    def put(self, request):
        u: User = request.user
        d = request.data
        if d.get("name"):
            name = str(d["name"]).strip()
            if len(name) < 2:
                return Response({"error": "Name must be at least 2 characters."}, status=400)
            u.name = name
        if "mobile" in d:
            mob = normalize_mobile(str(d["mobile"] or ""))
            if mob and mob != (u.mobile or ""):
                if User.objects.filter(mobile=mob).exclude(id=u.id).exists():
                    return Response({"error": "That mobile number is already linked to another account."}, status=409)
                u.mobile = mob
        if "avatar_data" in d:
            av = str(d["avatar_data"] or "")
            if len(av) > 400_000:
                return Response({"error": "Profile photo is too large (max ~300 KB)."}, status=400)
            if av and not av.startswith(("data:image/png;base64,", "data:image/jpeg;base64,", "data:image/webp;base64,")):
                return Response({"error": "Only PNG, JPEG, or WebP images are allowed."}, status=400)
            u.avatar_data = av
        u.save()

        if u.role == "coordinator" and hasattr(u, "coordinator_profile"):
            p = u.coordinator_profile
            for f in ("category", "qualification", "service_area", "bio"):
                if f in d:
                    setattr(p, f, d[f])
            if "experience_years" in d:
                p.experience_years = max(0, int(d["experience_years"]))
            for f in ("services", "availability", "charges"):
                if f in d:
                    setattr(p, f, d[f])
            p.save()
        elif u.role == "student" and hasattr(u, "student_profile"):
            p = u.student_profile
            for f in ("college", "college_id_no", "course", "year_of_study", "experience", "guardian_name", "guardian_phone"):
                if f in d:
                    setattr(p, f, str(d[f] or "").strip())
            if "age" in d:
                try:
                    age_val = int(d["age"])
                except (TypeError, ValueError):
                    return Response({"error": "Age must be a valid number."}, status=400)
                if not 15 <= age_val <= 45:
                    return Response({"error": "Please enter a valid student age (15–45)."}, status=400)
                if age_val < 18 and p.age >= 18:
                    p.guardian_consent_ok = False
                p.age = age_val
            if "guardian_consent_ok" in d:
                p.guardian_consent_ok = bool(d["guardian_consent_ok"])
            for f in ("free_slots", "available_days", "skills", "preferred_locations"):
                if f in d:
                    val = d[f]
                    if isinstance(val, str):
                        val = [item.strip() for item in val.split(",") if item.strip()]
                    if isinstance(val, list):
                        setattr(p, f, [str(x).strip() for x in val if str(x).strip()][:20])
            p.save()
        elif u.role == "employer" and hasattr(u, "employer_profile"):
            p = u.employer_profile
            for f in ("business_name", "contact_person", "business_type", "location", "address", "registration_no"):
                if f in d:
                    setattr(p, f, d[f])
            p.save()
        elif u.role == "senior" and hasattr(u, "senior_profile"):
            p = u.senior_profile
            p.elder_name = u.name
            for f in ("address", "district", "conditions", "medicines", "doctor_name", "hospital"):
                if f in d:
                    setattr(p, f, d[f])
            if "age" in d:
                p.age = int(d["age"])
            p.save()
        return Response({"user": serialize_user(u), "message": "Profile updated."})


class PreferencesView(APIView):
    def post(self, request):
        u: User = request.user
        if request.data.get("preferred_lang") in ("en", "ml"):
            u.preferred_lang = request.data["preferred_lang"]
        if "large_text" in request.data:
            u.large_text = bool(request.data["large_text"])
        u.save(update_fields=["preferred_lang", "large_text"])
        return Response({"user": serialize_user(u)})


class LinkSeniorView(APIView):
    def post(self, request):
        if request.user.role != "family":
            return Response({"error": "Only family members can link seniors."}, status=403)
        target = _find_user(request.data.get("identifier") or "")
        if not target or target.role != "senior":
            return Response({"error": "No senior citizen account found."}, status=404)
        FamilySeniorLink.objects.get_or_create(
            family=request.user,
            senior=target,
            defaults={"relation": request.data.get("relation") or "Family member"},
        )
        return Response({"user": serialize_user(request.user), "message": f"Linked to {target.name}."})


class NotificationsView(APIView):
    def get(self, request):
        qs = Notification.objects.filter(user=request.user).order_by("-id")[:60]
        return Response({
            "notifications": NotificationSerializer(qs, many=True).data,
            "unread_count": Notification.objects.filter(user=request.user, is_read=False).count(),
        })


class NotificationsReadAllView(APIView):
    def post(self, request):
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return Response({"ok": True})


class AdminOverviewView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        return Response({
            "pending_verifications": User.objects.filter(verified_status="pending").exclude(role="admin").count(),
            "escrow_held": Transaction.objects.filter(status="held").aggregate(s=Sum("amount"))["s"] or 0,
            "escrow_released": Transaction.objects.filter(status__in=("released", "paid")).aggregate(s=Sum("amount"))["s"] or 0,
            "open_jobs": Job.objects.filter(status="open").count(),
            "pending_jobs": Job.objects.filter(status="pending_verification").count(),
            "disputed_visits": Visit.objects.filter(status="disputed").count(),
            "total_visits": Visit.objects.count(),
        })


class AdminVerificationQueueView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        users = User.objects.exclude(role="admin").order_by("verified_status", "-id")
        out = []
        for u in users:
            ud = serialize_user(u)
            docs = Document.objects.filter(owner_user=u, is_verification_doc=True).order_by("-id")
            ud["verification_docs"] = [
                {
                    "id": d.id,
                    "category": d.category,
                    "title": d.title,
                    "orig_filename": d.orig_filename,
                    "review_status": d.review_status,
                }
                for d in docs
            ]
            out.append(ud)
        return Response({"users": out})


class AdminVerifyUserView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def post(self, request, user_id: int):
        target = User.objects.filter(id=user_id).first()
        if not target:
            return Response({"error": "User not found."}, status=404)
        decision = request.data.get("decision")
        note = request.data.get("note") or ""
        if decision not in ("verified", "rejected", "pending"):
            return Response({"error": "Invalid decision."}, status=400)
        target.verified_status = decision
        target.verification_note = note
        target.save(update_fields=["verified_status", "verification_note"])
        doc_st = "approved" if decision == "verified" else ("rejected" if decision == "rejected" else "pending")
        Document.objects.filter(owner_user=target, is_verification_doc=True).update(review_status=doc_st, review_note=note)
        if decision == "verified":
            if target.role == "student" and hasattr(target, "student_profile"):
                if "guardian_consent_ok" in request.data:
                    target.student_profile.guardian_consent_ok = bool(request.data["guardian_consent_ok"])
                    target.student_profile.save(update_fields=["guardian_consent_ok"])
            if target.role == "employer":
                Job.objects.filter(employer=target, status="pending_verification").update(status="open")
            Notification.objects.create(
                user=target, channel="email", title="Account Verified! ✓",
                body="Your Thanal profile has been verified by Admin. A Verified badge now appears on your profile.",
                category="verification",
            )
        elif decision == "rejected":
            Notification.objects.create(
                user=target, channel="email", title="Verification requires attention",
                body=note or "Please re-upload valid verification documents.",
                category="verification",
            )
        AuditLog.objects.create(actor=request.user, action=f"USER_{decision.upper()}", target_type="user", target_id=str(target.id), details=note)
        return Response({"ok": True, "decision": decision})


class AdminSuspendUserView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def post(self, request, user_id: int):
        target = User.objects.filter(id=user_id).first()
        if not target:
            return Response({"error": "User not found."}, status=404)
        if target.role == "admin":
            return Response({"error": "Admin accounts cannot be suspended here."}, status=400)
        suspended = bool(request.data.get("suspended", True))
        target.is_active = not suspended
        target.save(update_fields=["is_active"])
        SessionToken.objects.filter(user=target).delete()
        AuditLog.objects.create(
            actor=request.user,
            action="USER_SUSPENDED" if suspended else "USER_REACTIVATED",
            target_type="user",
            target_id=str(target.id),
        )
        Notification.objects.create(
            user=target,
            channel="app",
            title="Account suspended" if suspended else "Account reactivated",
            body="An administrator updated your account status.",
            category="account",
        )
        return Response({"ok": True, "is_active": target.is_active})


class AdminAuditLogsView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        logs = AuditLog.objects.select_related("actor").order_by("-id")[:100]
        return Response({"logs": AuditLogSerializer(logs, many=True).data})
