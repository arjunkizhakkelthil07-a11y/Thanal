# Thanal (തണൽ) – Django + React Full-Stack Project

Split architecture with **Django + Django REST Framework** in `backend/` and **React + Vite** in `frontend/`.

## Folder Structure

```text
thanal_django_react/
├── backend/                     # Django + DRF REST API
│   ├── manage.py
│   ├── requirements.txt
│   ├── .env.example
│   ├── thanal_backend/          # Django project settings & root URLs
│   ├── accounts/                # Custom User, one-time Gmail OTP, sessions, profiles, admin
│   ├── care/                    # Module 1: Coordinators, visits, escrow, vitals, Fernet docs
│   └── jobs/                    # Module 2: Student job board, EWYL 90-day limit, payouts
└── frontend/                    # React + Vite SPA
    ├── package.json
    ├── vite.config.js           # Proxies /api -> http://127.0.0.1:8000
    ├── index.html
    └── src/
        ├── api/client.js
        ├── context/AuthContext.jsx
        ├── i18n/translations.js
        ├── components/          # TopBar, NotificationsDrawer, VitalsChart
        └── pages/               # AuthPage + all 6 role dashboards
```

---

## Quick Start

### 1. Backend (Django)
```powershell
cd C:\Users\Arjun\Desktop\thanal_django_react\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# Edit .env with your Gmail address & Google App Password
python manage.py makemigrations accounts care jobs
python manage.py migrate
python manage.py create_thanal_admin
python manage.py runserver 127.0.0.1:8000
```

### 2. Frontend (React + Vite)
In a second PowerShell window:
```powershell
cd C:\Users\Arjun\Desktop\thanal_django_react\frontend
npm install
npm run dev
```

Open **http://localhost:5173** (Vite automatically proxies `/api/*` requests to Django at `http://127.0.0.1:8000`).

## Production Configuration

- Set `DATABASE_URL` to a PostgreSQL connection string. SQLite remains available when `DATABASE_URL` is omitted.
- Set `DJANGO_SECRET_KEY`, `THANAL_JWT_SECRET`, `DJANGO_ALLOWED_HOSTS`, and `CORS_ALLOWED_ORIGINS`.
- Set all SMTP variables for real email OTP delivery.
- Set Razorpay Checkout keys for visit payments and RazorpayX keys for real student payouts.
- Never enable `THANAL_PAYOUT_MODE=live` until payout account verification, completion checks, and webhook credentials are configured.
- Render configuration is provided in `render.yaml`. Vercel SPA routing is provided in `frontend/vercel.json`.

## Core API Groups

- Authentication: `/api/auth/register`, `/api/auth/verify-registration-otp`, `/api/auth/login/step1`, `/api/auth/login/verify`, `/api/auth/refresh`, `/api/auth/password/*`, `/api/auth/me`
- Profile/admin: `/api/profile`, `/api/preferences`, `/api/admin/overview`, `/api/admin/verification-queue`, `/api/admin/users/<id>/verify`, `/api/admin/users/<id>/status`
- Elder care: `/api/coordinators`, `/api/seniors/<id>`, `/api/visits`, `/api/vitals`, `/api/documents`, `/api/visits/<id>/payment/order`, `/api/visits/<id>/payment/verify`
- Jobs: `/api/jobs`, `/api/jobs/my-applications`, `/api/jobs/<id>/accept`, `/api/applications/<id>/action`, `/api/student/payout-methods`
- Webhooks: `/api/webhooks/razorpay`, `/api/webhooks/razorpayx`

## Current Implementation Status

Implemented and tested: Django startup, migrations, JWT access/refresh, role dashboards, OTP account flows, under-18 guard data, EWYL accounting, care authorization and visit creation, job search/apply/CRUD, payout destination security, and Razorpay Checkout order/signature verification.

Remaining provider-dependent items: real SMS/WhatsApp delivery, production media object storage, Razorpay account balance/payout reconciliation, and live payment-provider end-to-end sandbox certification.
