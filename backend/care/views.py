"""Care views: Coordinators, Seniors, SOS, Visits/Escrow, Vitals, Encrypted Documents, Transactions, Ratings."""

import base64
import hashlib
import hmac
import json
import mimetypes
import secrets
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from django.conf import settings
from django.db.models import Avg, Q
from django.utils import timezone
from django.http import HttpResponse
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import AuditLog, FamilySeniorLink, Notification, SeniorProfile, User
from accounts.permissions import IsAdminRole
from accounts.security import (
    ALLOWED_UPLOAD_EXTENSIONS,
    MAX_UPLOAD_BYTES,
    delete_encrypted_file,
    read_encrypted_file,
    store_encrypted_file,
)
from accounts.views import TASK_DEFAULT_FEES
from .models import Document, Rating, Transaction, Visit, VisitLog, VitalReading


def _razorpay_post(path: str, payload: dict) -> dict:
    if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
        raise RuntimeError("Razorpay credentials are not configured.")
    auth = base64.b64encode(
        f"{settings.RAZORPAY_KEY_ID}:{settings.RAZORPAY_KEY_SECRET}".encode("utf-8")
    ).decode("ascii")
    req = urllib.request.Request(
        f"https://api.razorpay.com/v1{path}",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Basic {auth}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Razorpay order failed (HTTP {exc.code}).") from exc
    except Exception as exc:
        raise RuntimeError("Razorpay order request failed.") from exc


def _can_access_senior(user: User, senior_id: int) -> bool:
    if user.role == "admin":
        return True
    if user.role == "senior" and user.id == senior_id:
        return True
    if user.role == "family":
        return FamilySeniorLink.objects.filter(family=user, senior_id=senior_id).exists()
    if user.role == "coordinator":
        return Visit.objects.filter(coordinator=user, senior_id=senior_id).exclude(status="cancelled").exists()
    return False


def _recompute_rating(user: User) -> None:
    agg = Rating.objects.filter(to_user=user).aggregate(avg=Avg("stars"))
    cnt = Rating.objects.filter(to_user=user).count()
    avg_s = round(float(agg["avg"] or 0.0), 2)
    if user.role == "coordinator" and hasattr(user, "coordinator_profile"):
        user.coordinator_profile.rating_avg = avg_s
        user.coordinator_profile.rating_count = cnt
        user.coordinator_profile.save(update_fields=["rating_avg", "rating_count"])
    elif user.role == "student" and hasattr(user, "student_profile"):
        user.student_profile.rating_avg = avg_s
        user.student_profile.rating_count = cnt
        user.student_profile.save(update_fields=["rating_avg", "rating_count"])
    elif user.role == "employer" and hasattr(user, "employer_profile"):
        user.employer_profile.rating_avg = avg_s
        user.employer_profile.rating_count = cnt
        user.employer_profile.save(update_fields=["rating_avg", "rating_count"])


def _serialize_visit(v: Visit) -> dict:
    sp = getattr(v.senior, "senior_profile", None)
    tx = Transaction.objects.filter(ref_type="visit", ref_id=v.id).order_by("-id").first()
    rat = Rating.objects.filter(ref_type="visit", ref_id=v.id).first()
    cor = None
    if v.coordinator:
        cp = getattr(v.coordinator, "coordinator_profile", None)
        cor = {
            "id": v.coordinator.id,
            "name": v.coordinator.name,
            "verified_status": v.coordinator.verified_status,
            "category": cp.category if cp else "",
            "rating_avg": cp.rating_avg if cp else 0,
        }
    return {
        "id": v.id,
        "senior_id": v.senior_id,
        "family_id": v.family_id,
        "coordinator_id": v.coordinator_id,
        "task_type": v.task_type,
        "scheduled_date": v.scheduled_date.isoformat(),
        "scheduled_time": v.scheduled_time,
        "instructions": v.instructions,
        "status": v.status,
        "amount": v.amount,
        "expense_amount": v.expense_amount,
        "visit_note": v.visit_note,
        "dispute_reason": v.dispute_reason,
        "created_at": v.created_at.isoformat(),
        "senior_name": sp.elder_name if sp else v.senior.name,
        "senior_district": sp.district if sp else "",
        "senior_address": sp.address if sp else "",
        "coordinator": cor,
        "logs": [
            {"id": l.id, "actor_name": l.actor.name, "status": l.status, "message": l.message, "created_at": l.created_at.isoformat()}
            for l in v.logs.select_related("actor").order_by("id")
        ],
        "transaction": (
            {
                "id": tx.id,
                "gateway_order_id": tx.gateway_order_id,
                "gateway_payment_id": tx.gateway_payment_id,
                "upi_id": tx.upi_id,
                "amount": tx.amount,
                "status": tx.status,
            }
            if tx
            else None
        ),
        "rating": {"stars": rat.stars, "review": rat.review} if rat else None,
    }


class CoordinatorListView(APIView):
    def get(self, request):
        area = (request.query_params.get("area") or "").strip().lower()
        service = (request.query_params.get("service") or "").strip().lower()
        only_verified = request.query_params.get("verified") == "1"
        qs = User.objects.select_related("coordinator_profile").filter(role="coordinator", is_active=True)
        if only_verified:
            qs = qs.filter(verified_status="verified")
        out = []
        for u in qs:
            p = getattr(u, "coordinator_profile", None)
            if not p:
                continue
            if area and area not in (p.service_area or "").lower():
                continue
            if service and not any(service in s.lower() for s in (p.services or [])):
                continue
            out.append({
                "id": u.id,
                "name": u.name,
                "verified_status": u.verified_status,
                "avatar_data": u.avatar_data,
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
            })
        return Response({"coordinators": out})


class SeniorDetailView(APIView):
    def get(self, request, senior_id: int):
        if not _can_access_senior(request.user, senior_id):
            return Response({"error": "Access denied."}, status=403)
        sp = SeniorProfile.objects.filter(user_id=senior_id).first()
        if not sp:
            return Response({"error": "Senior profile not found."}, status=404)
        return Response({"senior": {
            "user_id": sp.user_id, "elder_name": sp.elder_name, "age": sp.age, "address": sp.address,
            "district": sp.district, "conditions": sp.conditions, "medicines": sp.medicines,
            "doctor_name": sp.doctor_name, "hospital": sp.hospital,
            "emergency_contact_name": sp.emergency_contact_name,
            "emergency_contact_phone": sp.emergency_contact_phone,
            "preferred_lang": sp.preferred_lang,
        }})

    def put(self, request, senior_id: int):
        if request.user.role not in ("admin", "senior", "family") or not _can_access_senior(request.user, senior_id):
            return Response({"error": "Not authorised."}, status=403)
        sp = SeniorProfile.objects.filter(user_id=senior_id).first()
        if not sp:
            return Response({"error": "Senior profile not found."}, status=404)
        d = request.data
        for f in ("elder_name", "address", "district", "conditions", "medicines", "doctor_name", "hospital", "emergency_contact_name", "emergency_contact_phone", "preferred_lang"):
            if f in d:
                setattr(sp, f, d[f])
        if "age" in d:
            sp.age = int(d["age"])
        sp.save()
        return Response({"ok": True, "message": "Senior profile saved."})


class SeniorSosView(APIView):
    def post(self, request):
        if request.user.role not in ("senior", "family"):
            return Response({"error": "Not authorised."}, status=403)
        senior_id = request.user.id if request.user.role == "senior" else int(request.data.get("senior_id") or 0)
        if not _can_access_senior(request.user, senior_id):
            return Response({"error": "Not authorised."}, status=403)
        fam_ids = list(FamilySeniorLink.objects.filter(senior_id=senior_id).values_list("family_id", flat=True))
        cor_ids = list(Visit.objects.filter(senior_id=senior_id, coordinator__isnull=False).values_list("coordinator_id", flat=True).distinct())
        recipients = set(fam_ids + cor_ids)
        msg = request.data.get("message") or "Urgent SOS alert requested."
        for rid in recipients:
            Notification.objects.create(user_id=rid, channel="whatsapp", title="SOS Alert", body=msg, category="sos")
        AuditLog.objects.create(actor=request.user, action="SOS_ALERT", target_type="senior", target_id=str(senior_id), details=msg)
        return Response({"ok": True, "notified_count": len(recipients)})


class VisitListCreateView(APIView):
    def get(self, request):
        u: User = request.user
        if u.role == "admin":
            qs = Visit.objects.all()
        elif u.role == "family":
            s_ids = FamilySeniorLink.objects.filter(family=u).values_list("senior_id", flat=True)
            qs = Visit.objects.filter(senior_id__in=s_ids)
        elif u.role == "senior":
            qs = Visit.objects.filter(senior=u)
        elif u.role == "coordinator":
            qs = Visit.objects.filter(Q(coordinator=u) | Q(coordinator__isnull=True, status="requested"))
        else:
            return Response({"error": "Forbidden"}, status=403)
        return Response({"visits": [_serialize_visit(v) for v in qs.order_by("-id")]})

    def post(self, request):
        u: User = request.user
        if u.role not in ("family", "senior"):
            return Response({"error": "Only families or seniors can request visits."}, status=403)
        d = request.data
        if u.role == "senior":
            senior_id = u.id
            link = FamilySeniorLink.objects.filter(senior=u).first()
            family_id = link.family_id if link else u.id
        else:
            senior_id = int(d.get("senior_id") or 0)
            if not senior_id:
                link = FamilySeniorLink.objects.filter(family=u).first()
                if not link:
                    return Response({"error": "Please link a senior profile first."}, status=400)
                senior_id = link.senior_id
            if not _can_access_senior(u, senior_id):
                return Response({"error": "Not linked to this senior."}, status=403)
            family_id = u.id

        task_type = d.get("task_type") or ""
        if task_type not in TASK_DEFAULT_FEES:
            return Response({"error": "Invalid task type."}, status=400)
        try:
            scheduled_date = date.fromisoformat(str(d.get("scheduled_date") or "").strip())
        except ValueError:
            return Response({"error": "A valid scheduled_date (YYYY-MM-DD) is required."}, status=400)
        if scheduled_date < timezone.localdate():
            return Response({"error": "Scheduled date cannot be in the past."}, status=400)
        amount = TASK_DEFAULT_FEES[task_type]
        cor_id = d.get("coordinator_id") or None
        if cor_id:
            cor = User.objects.filter(id=cor_id, role="coordinator", verified_status="verified").first()
            if not cor:
                return Response({"error": "Only verified coordinators can be booked."}, status=400)
            cp = getattr(cor, "coordinator_profile", None)
            if cp and isinstance(cp.charges, dict):
                amount = int(cp.charges.get(task_type, amount))

        v = Visit.objects.create(
            senior_id=senior_id,
            family_id=family_id,
            coordinator_id=cor_id,
            task_type=task_type,
            scheduled_date=scheduled_date,
            scheduled_time=d.get("scheduled_time") or "10:00",
            instructions=d.get("instructions") or "",
            amount=amount,
        )
        Transaction.objects.create(
            ref_type="visit",
            ref_id=v.id,
            payer=u,
            payee_id=cor_id,
            amount=amount,
            upi_id=d.get("upi_id") or "",
            gateway_order_id=f"LOCAL-{v.id}-{secrets.token_hex(6).upper()}",
            gateway_payment_id="",
            status="pending",
            description=f"{task_type} payment pending verification",
        )
        VisitLog.objects.create(visit=v, actor=u, status="requested", message=f"Visit requested. ₹{amount} held in escrow.")
        return Response({"visit": _serialize_visit(v)}, status=201)


class VisitActionView(APIView):
    def post(self, request, visit_id: int):
        v = Visit.objects.filter(id=visit_id).first()
        if not v:
            return Response({"error": "Visit not found."}, status=404)
        u: User = request.user
        act = request.data.get("action")
        if act == "accept":
            if u.role != "coordinator" or u.verified_status != "verified":
                return Response({"error": "Verified coordinator required."}, status=403)
            v.status = "accepted"
            v.coordinator = u
            v.save()
            Transaction.objects.filter(ref_type="visit", ref_id=v.id).update(payee=u)
            VisitLog.objects.create(visit=v, actor=u, status="accepted", message=f"{u.name} accepted the visit.")
        elif act == "start" and v.coordinator_id == u.id:
            v.status = "in_progress"
            v.save()
            VisitLog.objects.create(visit=v, actor=u, status="in_progress", message="Visit started.")
        elif act == "log" and v.coordinator_id == u.id:
            VisitLog.objects.create(visit=v, actor=u, status=v.status, message=request.data.get("message") or "")
        elif act == "complete" and v.coordinator_id == u.id:
            v.status = "completed"
            v.visit_note = request.data.get("note") or ""
            v.expense_amount = max(0, int(request.data.get("expense_amount") or 0))
            v.save()
            VisitLog.objects.create(visit=v, actor=u, status="completed", message=f"Completed: {v.visit_note}")
        elif act == "confirm" and (u.role == "admin" or _can_access_senior(u, v.senior_id)):
            v.status = "confirmed"
            v.save()
            Transaction.objects.filter(ref_type="visit", ref_id=v.id).update(status="released")
            VisitLog.objects.create(visit=v, actor=u, status="confirmed", message=f"Confirmed. ₹{v.amount} released.")
        elif act == "dispute" and _can_access_senior(u, v.senior_id):
            v.status = "disputed"
            v.dispute_reason = request.data.get("reason") or ""
            v.save()
            VisitLog.objects.create(visit=v, actor=u, status="disputed", message=f"Dispute: {v.dispute_reason}")
        elif act == "cancel" and (u.role == "admin" or _can_access_senior(u, v.senior_id)):
            v.status = "cancelled"
            v.save()
            Transaction.objects.filter(ref_type="visit", ref_id=v.id).update(status="refunded")
            VisitLog.objects.create(visit=v, actor=u, status="cancelled", message="Cancelled and refunded.")
        else:
            return Response({"error": "Invalid action or permission."}, status=400)
        return Response({"visit": _serialize_visit(v)})


class VisitRateView(APIView):
    def post(self, request, visit_id: int):
        v = Visit.objects.filter(id=visit_id, status="confirmed").first()
        if not v or not v.coordinator or not _can_access_senior(request.user, v.senior_id):
            return Response({"error": "Cannot rate this visit."}, status=400)
        stars = int(request.data.get("stars") or 0)
        if not 1 <= stars <= 5:
            return Response({"error": "Stars must be 1–5."}, status=400)
        Rating.objects.update_or_create(
            ref_type="visit", ref_id=v.id, from_user=request.user, to_user=v.coordinator,
            defaults={"stars": stars, "review": request.data.get("review") or ""},
        )
        _recompute_rating(v.coordinator)
        return Response({"ok": True})


class AdminResolveDisputeView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def post(self, request, visit_id: int):
        v = Visit.objects.filter(id=visit_id, status="disputed").first()
        if not v:
            return Response({"error": "Visit is not disputed."}, status=400)
        res = request.data.get("resolution")
        if res == "release":
            v.status = "confirmed"
            Transaction.objects.filter(ref_type="visit", ref_id=v.id).update(status="released")
        elif res == "refund":
            v.status = "cancelled"
            Transaction.objects.filter(ref_type="visit", ref_id=v.id).update(status="refunded")
        else:
            return Response({"error": "Resolution must be release or refund."}, status=400)
        v.save()
        VisitLog.objects.create(visit=v, actor=request.user, status="resolved", message=f"Admin resolved: {res}")
        return Response({"ok": True})


class VitalsView(APIView):
    def get(self, request):
        sid = request.query_params.get("senior_id")
        if sid:
            senior_id = int(sid)
        elif request.user.role == "senior":
            senior_id = request.user.id
        elif request.user.role == "family":
            link = FamilySeniorLink.objects.filter(family=request.user).first()
            if not link:
                return Response({"vitals": []})
            senior_id = link.senior_id
        else:
            return Response({"vitals": []})
        if not _can_access_senior(request.user, senior_id):
            return Response({"error": "Access denied."}, status=403)
        rows = VitalReading.objects.filter(senior_id=senior_id).order_by("recorded_at", "id")
        return Response({"senior_id": senior_id, "vitals": [
            {
                "id": r.id, "systolic": r.systolic, "diastolic": r.diastolic, "sugar": r.sugar,
                "sugar_type": r.sugar_type, "pulse": r.pulse, "spo2": r.spo2, "note": r.note,
                "recorded_at": r.recorded_at.isoformat(),
            }
            for r in rows
        ]})

    def post(self, request):
        d = request.data
        senior_id = int(d.get("senior_id") or 0)
        if not senior_id and request.user.role == "senior":
            senior_id = request.user.id
        if not senior_id or not _can_access_senior(request.user, senior_id):
            return Response({"error": "Not authorised."}, status=403)
        r = VitalReading.objects.create(
            senior_id=senior_id,
            recorded_by=request.user,
            systolic=int(d["systolic"]),
            diastolic=int(d["diastolic"]),
            sugar=int(d["sugar"]),
            sugar_type=d.get("sugar_type") or "fasting",
            pulse=int(d["pulse"]) if d.get("pulse") else None,
            spo2=int(d["spo2"]) if d.get("spo2") else None,
            note=d.get("note") or "",
        )
        return Response({"vital": {"id": r.id}}, status=201)


class DocumentListCreateView(APIView):
    def get(self, request):
        sid = request.query_params.get("senior_id")
        scope = request.query_params.get("scope")
        if sid:
            if not _can_access_senior(request.user, int(sid)):
                return Response({"error": "Access denied."}, status=403)
            qs = Document.objects.filter(senior_id=int(sid))
        elif scope == "verification":
            qs = Document.objects.filter(owner_user=request.user, is_verification_doc=True)
        elif request.user.role == "admin":
            qs = Document.objects.all()[:200]
        else:
            qs = Document.objects.filter(Q(owner_user=request.user) | Q(uploaded_by=request.user))
        return Response({"documents": [
            {
                "id": d.id, "category": d.category, "title": d.title, "orig_filename": d.orig_filename,
                "size_bytes": d.size_bytes, "is_verification_doc": d.is_verification_doc,
                "review_status": d.review_status, "review_note": d.review_note,
                "created_at": d.created_at.isoformat(),
            }
            for d in qs
        ]})

    def post(self, request):
        b = request.data
        filename = str(b.get("filename") or "document.txt")
        if Path(filename).suffix.lower() not in ALLOWED_UPLOAD_EXTENSIONS:
            return Response({"error": "Unsupported file type."}, status=400)
        b64 = b.get("content_base64") or ""
        if "," in b64 and b64.startswith("data:"):
            b64 = b64.split(",", 1)[1]
        raw = base64.b64decode(b64)
        if not raw or len(raw) > MAX_UPLOAD_BYTES:
            return Response({"error": "Invalid or oversized file."}, status=400)
        senior_id = b.get("senior_id") or None
        if senior_id and not _can_access_senior(request.user, int(senior_id)):
            return Response({"error": "Access denied."}, status=403)
        stored_name, safe_name, sha_plain = store_encrypted_file(raw, filename)
        is_ver = bool(b.get("is_verification_doc"))
        doc = Document.objects.create(
            owner_user_id=int(senior_id) if senior_id else request.user.id,
            senior_id=int(senior_id) if senior_id else None,
            category=b.get("category") or "Other",
            title=b.get("title") or safe_name,
            orig_filename=safe_name,
            mime_type=b.get("mime_type") or mimetypes.guess_type(filename)[0] or "application/octet-stream",
            size_bytes=len(raw),
            stored_name=stored_name,
            sha256_plain=sha_plain,
            is_verification_doc=is_ver,
            review_status="pending" if is_ver else "approved",
            uploaded_by=request.user,
        )
        return Response({"document": {"id": doc.id, "title": doc.title}}, status=201)


class DocumentDownloadView(APIView):
    def get(self, request, doc_id: int):
        doc = Document.objects.filter(id=doc_id).first()
        if not doc:
            return Response({"error": "Not found."}, status=404)
        allowed = (
            request.user.role == "admin"
            or doc.owner_user_id == request.user.id
            or doc.uploaded_by_id == request.user.id
            or (doc.senior_id and _can_access_senior(request.user, doc.senior_id))
        )
        if not allowed:
            return Response({"error": "Access denied."}, status=403)
        raw = read_encrypted_file(doc.stored_name)
        resp = HttpResponse(raw, content_type=doc.mime_type)
        resp["Content-Disposition"] = f'attachment; filename="{doc.orig_filename}"'
        return resp


class DocumentDeleteView(APIView):
    def delete(self, request, doc_id: int):
        doc = Document.objects.filter(id=doc_id).first()
        if not doc:
            return Response({"error": "Not found."}, status=404)
        if request.user.role != "admin" and doc.uploaded_by_id != request.user.id and doc.owner_user_id != request.user.id:
            return Response({"error": "Forbidden."}, status=403)
        delete_encrypted_file(doc.stored_name)
        doc.delete()
        return Response({"ok": True})


class RazorpayVisitOrderView(APIView):
    def post(self, request, visit_id: int):
        visit = Visit.objects.filter(id=visit_id).first()
        if not visit:
            return Response({"error": "Visit not found."}, status=404)
        if not _can_access_senior(request.user, visit.senior_id) and visit.family_id != request.user.id:
            return Response({"error": "Access denied."}, status=403)
        tx = Transaction.objects.filter(ref_type="visit", ref_id=visit.id).order_by("-id").first()
        if not tx:
            return Response({"error": "Transaction not found."}, status=404)
        if tx.status in ("held", "released", "paid"):
            return Response({"error": "This visit payment is already completed.", "transaction": tx.status}, status=409)
        try:
            order = _razorpay_post("/orders", {
                "amount": int(tx.amount) * 100,
                "currency": "INR",
                "receipt": f"visit-{visit.id}",
                "notes": {"visit_id": str(visit.id), "family_id": str(request.user.id)},
            })
        except RuntimeError as exc:
            return Response({"error": str(exc)}, status=503)
        tx.gateway_order_id = str(order["id"])
        tx.save(update_fields=["gateway_order_id", "updated_at"])
        return Response({
            "order_id": order["id"],
            "amount": int(order["amount"]),
            "currency": "INR",
            "key_id": settings.RAZORPAY_KEY_ID,
        })


class RazorpayVisitVerifyView(APIView):
    def post(self, request, visit_id: int):
        visit = Visit.objects.filter(id=visit_id).first()
        if not visit:
            return Response({"error": "Visit not found."}, status=404)
        if not _can_access_senior(request.user, visit.senior_id) and visit.family_id != request.user.id:
            return Response({"error": "Access denied."}, status=403)
        if not settings.RAZORPAY_KEY_SECRET:
            return Response({"error": "Razorpay credentials are not configured."}, status=503)
        tx = Transaction.objects.filter(ref_type="visit", ref_id=visit.id).order_by("-id").first()
        if not tx:
            return Response({"error": "Transaction not found."}, status=404)
        order_id = str(request.data.get("razorpay_order_id") or "")
        payment_id = str(request.data.get("razorpay_payment_id") or "")
        signature = str(request.data.get("razorpay_signature") or "")
        if order_id != tx.gateway_order_id:
            return Response({"error": "Payment order mismatch."}, status=400)
        signed = f"{order_id}|{payment_id}".encode("utf-8")
        expected = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode("utf-8"),
            signed,
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, signature):
            return Response({"error": "Payment signature verification failed."}, status=400)
        tx.gateway_payment_id = payment_id
        tx.status = "held"
        tx.save(update_fields=["gateway_payment_id", "status", "updated_at"])
        VisitLog.objects.create(
            visit=visit,
            actor=request.user,
            status="payment_held",
            message="Razorpay payment verified by the backend; funds are held pending confirmation.",
        )
        return Response({"ok": True, "status": "held", "transaction_id": tx.id})


class RazorpayWebhookView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        secret = settings.RAZORPAY_WEBHOOK_SECRET
        signature = str(request.headers.get("X-Razorpay-Signature") or "")
        raw = request.body
        if not secret or not signature:
            return Response({"error": "Webhook secret or signature missing."}, status=400)
        expected = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            return Response({"error": "Invalid webhook signature."}, status=400)
        payload = json.loads(raw.decode("utf-8"))
        payment = (payload.get("payload") or {}).get("payment", {}).get("entity") or {}
        order_id = str(payment.get("order_id") or "")
        payment_id = str(payment.get("id") or "")
        tx = Transaction.objects.filter(ref_type="visit", gateway_order_id=order_id).first()
        if tx and payload.get("event") == "payment.captured":
            tx.gateway_payment_id = payment_id
            tx.status = "held"
            tx.save(update_fields=["gateway_payment_id", "status", "updated_at"])
        return Response({"ok": True})


class TransactionListView(APIView):
    def get(self, request):
        qs = Transaction.objects.select_related("payer", "payee")
        if request.user.role != "admin":
            qs = qs.filter(Q(payer=request.user) | Q(payee=request.user))
        return Response({"transactions": [
            {
                "id": t.id, "gateway_order_id": t.gateway_order_id, "gateway_payment_id": t.gateway_payment_id,
                "description": t.description, "method": t.method, "upi_id": t.upi_id,
                "payer_name": t.payer.name, "payee_name": t.payee.name if t.payee else "Escrow",
                "amount": t.amount, "status": t.status, "created_at": t.created_at.isoformat(),
            }
            for t in qs.order_by("-id")[:200]
        ]})


class RatingListView(APIView):
    def get(self, request):
        uid = int(request.query_params.get("user_id") or request.user.id)
        rows = Rating.objects.select_related("from_user").filter(to_user_id=uid).order_by("-id")
        return Response({"ratings": [
            {"id": r.id, "from_name": r.from_user.name, "stars": r.stars, "review": r.review, "created_at": r.created_at.isoformat()}
            for r in rows
        ]})
