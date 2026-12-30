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
