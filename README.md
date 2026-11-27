# ClinicMS

[![CI](https://github.com/arjunkadampatil/clinicms/actions/workflows/ci.yml/badge.svg)](https://github.com/arjunkadampatil/clinicms/actions/workflows/ci.yml)
[![Live demo](https://img.shields.io/badge/demo-live-4F46E5)](https://clinicms-sigma.vercel.app)
![Python](https://img.shields.io/badge/python-3.12-3776AB)
![Django](https://img.shields.io/badge/django-5.2_LTS-0C4B33)
![Coverage](https://img.shields.io/badge/coverage-95%25-06B6D4)
[![License: MIT](https://img.shields.io/badge/license-MIT-slate)](LICENSE)

**Clinic management for small practices: conflict-free appointment booking, a front-desk queue, digital prescriptions and automatic invoices, with a dashboard for every role.**

**Live demo:** https://clinicms-sigma.vercel.app. The demo data is rebuilt every night, so today's queue always looks live.

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `Demo@1234` |
| Doctor | `doctor` | `Demo@1234` |
| Receptionist | `reception` | `Demo@1234` |
| Patient | `patient` | `Demo@1234` |

The login page has one-click buttons for each role. All data is fictional.

![Admin dashboard](docs/screenshots/admin-dashboard.png)

| Booking with live slots | Doctor calendar | Patient (mobile, 360px) |
|---|---|---|
| ![Booking](docs/screenshots/book.png) | ![Calendar](docs/screenshots/doctor-calendar.png) | ![Patient mobile](docs/screenshots/patient-mobile.png) |

Dark mode: [admin dashboard](docs/screenshots/admin-dashboard-dark.png)

---

## Features

**Appointments**
- Doctors set weekly consulting hours, and patients only see slots that are actually free.
- **No double-booking.** A partial unique index on `(doctor, start) WHERE status <> 'cancelled'` plus a row lock on the doctor during booking means two concurrent requests can never take the same slot. A patient also can't hold two overlapping appointments.
- Status flow `booked → checked_in → completed`, with `cancelled` reachable from either active state. Each transition is permission-checked: only the front desk can check patients in, and only the assigned doctor can complete a visit.
- A confirmation email goes out on booking and a notice on cancellation. In development they print to the console.
- FullCalendar week/day/month/list views. The front desk can filter by doctor.

**Consultations, prescriptions and billing**
- The doctor records notes, diagnosis, advice, follow-up and any number of medicines (dosage, duration, quantity).
- Completing a consultation **generates the invoice automatically**: the consultation fee plus each dispensed medicine at the price on the day it was prescribed.
- The front desk collects payment (cash/UPI/card) with an optional discount.
- **PDF prescription and PDF invoice**, viewable inline or downloadable.

**Role-based access**
- Four roles (Admin, Doctor, Receptionist, Patient), backed by **Django groups**. Every view uses a `role_required` decorator or `RoleRequiredMixin`.
- Object-level scoping: patients see only their own records, and doctors see only their own appointments and patients. Anything outside that scope returns 404, so record IDs can't be probed.

**Dashboards**
- **Admin/Reception:** KPIs (today's appointments, month revenue, patients, unpaid invoices), appointments-per-week and revenue-trend charts, an actionable today's queue, doctor workload and invoices awaiting payment.
- **Doctor:** today's schedule with one-click "Start consultation", upcoming bookings and a weekly trend.
- **Patient:** next appointment, prescriptions with PDF download, invoices.
- Searchable, filterable, paginated tables; toasts; empty states; light and dark mode; responsive down to 360px.

**REST API**: 17 operations, JWT auth, Swagger at [`/api/docs/`](https://clinicms-sigma.vercel.app/api/docs/).

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI[Django templates<br/>Tailwind + Chart.js + FullCalendar]
        APIc[API clients / Swagger]
    end
    UI -- session auth --> Views
    APIc -- JWT --> DRF[DRF viewsets]
    UI -- fetch slots --> DRF

    subgraph Django
        Views[Views + role_required] --> Services
        DRF --> Services
        Services[appointments.services<br/>book · transition · slots]
        Services --> Billing[billing.services<br/>generate_invoice]
        Services -- on_commit --> Mail[Email notifications]
        Views --> PDF[xhtml2pdf<br/>prescription · invoice]
    end
    Services --> DB[(PostgreSQL / Neon<br/>SQLite locally)]
    Billing --> DB
```

The business rules live in `appointments/services.py` and `billing/services.py`. The HTML views and the REST API both call these same functions, so the web app and the API cannot drift apart.

```mermaid
stateDiagram-v2
    [*] --> booked: patient / front desk books
    booked --> checked_in: front desk
    booked --> cancelled: patient · doctor · front desk
    checked_in --> completed: assigned doctor (creates invoice)
    checked_in --> cancelled: doctor · front desk
    completed --> [*]
    cancelled --> [*]
```

## Tech stack

| Layer | Tools |
|---|---|
| Backend | Python 3.12, Django 5.2 LTS, Django REST Framework, SimpleJWT, drf-spectacular |
| Database | PostgreSQL (Neon) in production via `dj-database-url`, SQLite locally |
| Frontend | Django templates, Tailwind CSS v4, Chart.js, FullCalendar, vanilla JS |
| PDFs | xhtml2pdf |
| Testing | pytest, pytest-django, pytest-cov (CI runs against PostgreSQL 16) |
| Quality | Ruff (lint + format), GitHub Actions |
| Deploy | Vercel (Python runtime + Cron) with Neon PostgreSQL; Render blueprint as an alternative |

## Run locally

```bash
git clone https://github.com/arjunkadampatil/clinicms.git
cd clinicms
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # then set SECRET_KEY (DEBUG=True is fine locally)
python manage.py migrate
python manage.py seed_demo         # demo users + ~2 months of activity
python manage.py runserver
```

Open http://127.0.0.1:8000 and use any demo login above.

Rebuilding the CSS is only needed after changing templates (the compiled `static/css/app.css` is committed):

```bash
npm install
npm run build:css     # or: npm run watch:css
```

`seed_demo` builds everything in memory and writes it with bulk inserts (about 3 s for ~1,900 appointments). Options: `--reset` (wipe and rebuild), `--patients 60`, `--days-back 60`, `--days-ahead 14`, `--seed 42`.

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `SECRET_KEY` | in production | Django secret key. The app refuses to start without it when `DEBUG` is off. |
| `DEBUG` | no | `True` for local development only. Defaults to `False`. |
| `DATABASE_URL` | no | PostgreSQL URL (e.g. Neon). Empty means local SQLite. |
| `ALLOWED_HOSTS` | no | Comma-separated hosts. Vercel and Render hostnames are added automatically. |
| `CSRF_TRUSTED_ORIGINS` | no | Comma-separated origins with scheme. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` | no | SMTP settings. Without `EMAIL_HOST`, emails print to the console. |
| `DEFAULT_FROM_EMAIL` | no | Sender address. |
| `DEMO_MODE` | no | Shows demo logins on the login page and seeds demo data on deploy. Defaults to `True`. |
| `CRON_SECRET` | for the nightly reset | Random string. Vercel Cron sends it as `Authorization: Bearer …` to `/cron/reseed/`. Without it (or with `DEMO_MODE=False`) the endpoint returns 404. |

## API

Interactive docs: **`/api/docs/`** (Swagger) and `/api/redoc/`. Raw schema: `/api/schema/`.

| Method | Endpoint | Who | Description |
|---|---|---|---|
| POST | `/api/auth/token/` | anyone | Exchange username/password for JWT access + refresh |
| POST | `/api/auth/token/refresh/` | anyone | New access token |
| GET | `/api/doctors/` | signed in | Active doctors with fees |
| GET | `/api/doctors/{id}/slots/?date=YYYY-MM-DD` | signed in | Free slots |
| GET | `/api/appointments/?status=&date=&doctor=` | signed in | Appointments visible to the caller |
| POST | `/api/appointments/` | patient, front desk | Book (returns **409** if the slot is taken) |
| POST | `/api/appointments/{id}/check-in/` | front desk | Check in |
| POST | `/api/appointments/{id}/complete/` | assigned doctor | Complete and generate invoice |
| POST | `/api/appointments/{id}/cancel/` | per status rules | Cancel |
| GET/POST | `/api/patients/` | staff (doctors read-only) | Search / register patients |
| GET/PUT/PATCH | `/api/patients/{id}/` | staff | Patient details |
| GET | `/api/patients/me/` | patient | Own profile |

```bash
TOKEN=$(curl -s -X POST https://clinicms-sigma.vercel.app/api/auth/token/ \
  -H "Content-Type: application/json" \
  -d '{"username":"patient","password":"Demo@1234"}' | jq -r .access)

curl -s "https://clinicms-sigma.vercel.app/api/doctors/1/slots/?date=2026-12-01" \
  -H "Authorization: Bearer $TOKEN"
```

## Tests

```bash
pytest --cov
```

**118 tests, 95% coverage.** CI runs them against PostgreSQL 16 and fails below 80%. They cover:

- **Booking conflicts:** double-booking, the DB constraint without the service layer, cancelled-slot reuse, overlapping patient bookings, off-grid times, past times and non-doctors.
- **Status machine and permissions:** every role against every gated page, object-level 404s, POST-only actions.
- **Billing:** fee plus medicine lines, frozen prices, discounts, sequential invoice numbers, paid invoices never rebuilt.
- **API:** JWT, 201/400/403/409 paths, scoping and filters, OpenAPI schema generation.
- **End-to-end forms:** signup, booking, consultation formset, payment, availability editing, PDFs and the seed command.
- **Ops:** the cron endpoint's auth (missing, wrong and lookalike tokens; GET only; hidden when not configured) and `requirements.txt`/`pyproject.toml` parity.

## Deploy

### Vercel + Neon (live demo)

1. Import the repo in **Vercel**. Django is detected automatically and dependencies come from `pyproject.toml`.
2. Add the **Neon** integration (Storage → Neon). It creates the database and sets `DATABASE_URL`.
3. Set the environment variables `SECRET_KEY`, `DEBUG=False`, `DEMO_MODE=True` and `CRON_SECRET` (any long random string).
4. Set the build command to `python manage.py migrate --no-input && python manage.py seed_demo`.
5. Deploy. [`vercel.json`](vercel.json) registers a daily cron (18:30 UTC, which is midnight IST) that calls `/cron/reseed/` to rebuild the demo data.

### Render + Neon (alternative)

1. Create a free **Neon** project and copy the pooled connection string.
2. On **Render**, choose **New → Blueprint** and select this repo. Render reads [`render.yaml`](render.yaml).
3. Paste the Neon string into `DATABASE_URL`. `SECRET_KEY` is generated automatically.
4. Deploy. `build.sh` installs dependencies, collects static files, migrates and seeds demo data.

`requirements.txt` (Render, local) and `pyproject.toml` (Vercel) must list the same pinned dependencies. A test fails CI if they drift.

## Lighthouse (local production build)

| Page | Performance | Accessibility | Best practices | SEO |
|---|---|---|---|---|
| Landing | 100 | 100 | 100 | 100 |
| Login | 100 | 100 | 100 | 100 |
| Admin dashboard | 100 | 100 | 100 | n/a |
| Appointments list | 100 | 100 | 100 | n/a |

## What changed in v2

The original version was a working prototype. v2 is a ground-up rebuild on the same three Django apps:

| Area | v1 | v2 |
|---|---|---|
| Security | Hard-coded `SECRET_KEY`, `DEBUG=True`, empty `ALLOWED_HOSTS` | Environment-driven settings, HTTPS/HSTS/secure cookies in production, refuses to boot without a key |
| Access control | Ad-hoc `role` checks; some views had none (any logged-in user could add or edit prescriptions); a middleware **logged users out whenever they visited `/`** | Django groups plus `role_required`/`RoleRequiredMixin`; object-level scoping everywhere |
| Booking | Exact-timestamp check only, race-prone; no availability rules | Slot grid from doctor availability, partial unique index plus row lock, patient-overlap check |
| Statuses | `pending/completed/cancelled` | `booked → checked_in → completed/cancelled` with permission-checked transitions |
| Billing | none | Automatic invoices, payments, discounts, PDF |
| Prescriptions | Single free-text medicine field; print view | Structured multi-medicine prescriptions with frozen prices; PDF |
| API | DRF installed but unused | 17 documented operations with JWT |
| Broken code | Views referencing missing templates (`dashboard/patient.html`, `appointments/availability.html`, …), redirects to a nonexistent `home` URL, a `details` field that didn't exist, a migration named `000X_…` | Removed or rewritten |
| Repo hygiene | `venv/` (8,300+ files), `db.sqlite3` with real users' emails, `__pycache__` committed | Purged from history; `.gitignore` and `.env.example` |
| Tests / CI | none | 118 tests, 95% coverage, GitHub Actions on PostgreSQL |
| UI | Mixed templates | Single design system, dark mode, 360px responsive, accessibility pass (Lighthouse 100) |

## Roadmap

- SMS/WhatsApp reminders the day before an appointment
- Doctor leave and holiday blocking on top of weekly hours
- Medicine stock tracking with low-stock alerts
- Online payment (UPI intent / Razorpay) for invoices
- Patient document uploads (lab reports)

## Team & credits

ClinicMS started as a team project during the **InternPro software development internship (Jul–Sep 2025)**. Original team:

- **Arjun Kadam** ([@arjunkadampatil](https://github.com/arjunkadampatil))
- **Himanshu Kumar** ([@Himanshu-86](https://github.com/Himanshu-86)): hosted the original repository; its full commit history is preserved here.
- **Puneet Kumar**
- **Dhanalaxmi**

**This version (v2)** was rebuilt by Arjun Kadam: everything listed under "What changed in v2".

## License

[MIT](LICENSE)
