# MPLAD Monitor

**Development of an AI-Powered System to Detect Anomalies, Fraud, and Inefficiencies in MPLAD Scheme Implementation**

An academic Django web application for the course **INT253 – Web Development using Python**. It manages
development projects under the Members of Parliament Local Area Development Scheme (MPLADS), tracks budgets,
expenditure and progress, and uses a transparent rule-based engine to flag records that require human verification.

> **Academic disclaimer:** This is a demonstration project. All data is fictional. It is not connected to any
> government database or official MPLADS API, and it does not use a trained machine-learning model. Flags are
> *potential anomalies*, never proof of fraud.

---

## 1. Features

| Module | What it does |
|---|---|
| **Authentication** | Login/logout written as function-based views, "Keep me signed in" (session expiry), safe `?next=` redirects, POST-only logout |
| **Roles and permissions** | Two Django Groups, **Administrator** and **Staff**, with permissions checked on every view (`@permission_required`) and in templates (`perms`) |
| **Projects** | Full CRUD, search (name, location, district, agency), filter by state/status/overdue, pagination, status badges |
| **Expenditure** | Record/edit/delete bills, validation (amount > 0, date not in future, not before project start), over-budget warning, filtered totals |
| **Progress** | Progress history timeline, progress can't decrease, overdue detection with "Overdue by N days" badge |
| **Anomaly engine** | Six rules: budget overrun, potential duplicates, overdue, invalid expenditure, inconsistent data, suspicious utilization |
| **Anomaly review** | Filter by severity/status/type, detail page, *Mark reviewed* (Staff and Admin), *Mark resolved* (Admin only), required remarks, audit trail |
| **Dashboard** | Fund ledger (allocated/spent/remaining), project counts, pending anomalies by severity, two Chart.js charts, recent lists, session-based "recently viewed" |
| **Reports** | State-wise summary, spending vs progress gaps, spending by category, anomalies by type; printable |
| **Admin panel** | Customised Django admin with list filters, search and inline progress history |

### Role permissions

| Action | Administrator | Staff |
|---|:-:|:-:|
| View projects, expenditure, anomalies, dashboard, reports | ✅ | ✅ |
| Add / edit projects, record expenditure, update progress | ✅ | ✅ |
| Delete projects or expenditure | ✅ | ❌ |
| Run anomaly detection | ✅ | ❌ |
| Mark anomaly reviewed | ✅ | ✅ |
| Mark anomaly resolved | ✅ | ❌ |
| Open Django admin panel | ✅ | ❌ |

---

## 2. Technology

Python 3.10+ · Django 5.2 (LTS) · SQLite · Bootstrap 5.3 · Bootstrap Icons · Chart.js 4 · Public Sans font.

Only **one** Python package is needed (Django). Bootstrap, Chart.js, icons and the font are stored inside
`static/vendor` and `static/fonts`, so **the project runs without an internet connection** (useful in a lab or viva).

---

## 3. Installation and running

### Quick setup (recommended)

1. Install **Python 3.10 or newer** from python.org. On Windows, tick *"Add Python to PATH"* during installation.
2. Unzip the project and open a terminal **inside the `MPLAD_Monitor` folder** (the one containing `manage.py`).
3. Run the setup script once:
   - **Windows:** double-click `setup_windows.bat` (or run it in Command Prompt)
   - **macOS / Linux:** `sh setup_mac_linux.sh`
4. Start the server (see "Every time you run the project" below).

### Manual setup (same steps, one at a time)

```bash
# 1. Create a virtual environment (an isolated place for this project's packages)
python -m venv venv

# 2. Activate it
venv\Scripts\activate          # Windows
source venv/bin/activate       # macOS / Linux

# 3. Install Django
pip install -r requirements.txt

# 4. Create the database tables in db.sqlite3
python manage.py migrate

# 5. Load roles, demo users and sample data (also runs anomaly detection)
python manage.py seed_data

# 6. Start the development server
python manage.py runserver
```

### Every time you run the project

```bash
venv\Scripts\activate          # Windows   (or: source venv/bin/activate)
python manage.py runserver
```

Open **http://127.0.0.1:8000/** in your browser. Stop the server with `Ctrl + C`.

### Demo accounts

| Role | Username | Password |
|---|---|---|
| Administrator (also Django superuser) | `admin` | `Admin@123` |
| Staff | `staff` | `Staff@123` |

---

## 4. Database and sample data

| Command | Purpose |
|---|---|
| `python manage.py migrate` | Creates all tables in `db.sqlite3` |
| `python manage.py setup_roles` | Creates/updates the Administrator and Staff groups and their permissions |
| `python manage.py seed_data` | Loads 20 fictional projects across 7 states, 84 expenditure records, 57 progress updates, 2 demo users, then runs detection |
| `python manage.py seed_data --reset` | Deletes all project data and loads it again (use before a demo for a clean state) |
| `python manage.py seed_data --force` | Required to seed when `DJANGO_DEBUG=False`. Without it the command refuses, because it creates demo users with known passwords (`Admin@123` / `Staff@123`) |
| `python manage.py seed_data --no-detect` | Loads data but leaves anomalies empty, so you can run detection **live** in the viva |
| `python manage.py createsuperuser` | Creates your own admin login |

All sample dates are calculated relative to **today**, so overdue projects always look realistic.

### Planted problems (what the engine should find)

The sample data deliberately contains examples of all **seven rules**, so each can be demonstrated. Seeding with detection produces **16 anomalies**: 14 planted problems plus 2 statistical outliers.

| Rule | Example project | Expected severity |
|---|---|---|
| Budget overrun | Community Hall at Ward 7 (113% spent) | High |
| Duplicate bill number | Construction of CC Road… (same bill entered twice) | High |
| Duplicate amount/date/vendor | Stormwater Drain in Ward 9 | Medium |
| Overdue | Open Gym (20 days), Rural Link Road (60 days), Primary Health Sub-Centre (150 days) | Low / Medium / High |
| Invalid expenditure | Public Library (negative amount), Open Gym (bill before start date), Bus Shelters (future date) | High |
| Inconsistent data | Crematorium Shed (Completed at 85%), High-Mast Lights (100% but Ongoing), Multipurpose Community Hall (Not Started with spending) | Medium |
| Suspicious utilization | Indoor Sports Complex (82% spent, 25% done), RO Plant (70% spent, 35% done) | High / Medium |
| Statistical outliers | Community Health Centre Ambulance (amount far from the median / z-score threshold) | High / Medium |

Total: **16 anomalies** (1 + 2 + 3 + 3 + 3 + 2 + 2 across the seven rules; the first six rules account for the 14 planted problems). The seed script also shows the review workflow: one marked *Reviewed* by Staff, one
*Resolved* by the Administrator after the bad date was corrected.

---

## 5. Project structure

```
MPLAD_Monitor/
├── manage.py
├── requirements.txt
├── README.md
├── setup_windows.bat / setup_mac_linux.sh
├── mplad_monitor/            ← project configuration
│   ├── settings.py           ← apps, templates, static, SQLite, login URLs, messages
│   ├── urls.py               ← root URLs, include() for each app
│   ├── form_utils.py         ← BootstrapFormMixin (adds Bootstrap classes to all forms)
│   ├── utils.py              ← paginate() helper
│   └── test_helpers.py       ← shared test data helpers
├── accounts/                 ← login, logout, profile, roles
│   ├── views.py, forms.py, urls.py, tests.py
│   └── management/commands/setup_roles.py
├── projects/                 ← projects and progress
│   ├── models.py             ← Project, ProgressUpdate
│   ├── views.py, forms.py, urls.py, admin.py, tests.py
│   ├── templatetags/mplad_extras.py   ← |inr  |lakh  |clamp_percent filters
│   └── management/commands/seed_data.py
├── finance/                  ← expenditure
│   └── models.py (Expenditure), views.py, forms.py, urls.py, admin.py, tests.py
├── anomalies/                ← rule engine and review
│   ├── detection.py          ← THE SEVEN RULES
│   └── models.py (Anomaly), views.py, forms.py, urls.py, admin.py, tests.py
├── dashboard/                ← dashboard and reports (no models)
│   └── views.py, urls.py, context_processors.py, tests.py
├── templates/
│   ├── base.html             ← master layout (template inheritance)
│   ├── 403.html, 404.html
│   ├── partials/             ← navbar, messages, pagination, form field
│   └── accounts/ projects/ finance/ anomalies/ dashboard/
├── static/
│   ├── css/style.css
│   ├── js/dashboard_charts.js
│   ├── images/favicon.svg
│   ├── fonts/                ← Public Sans (local)
│   └── vendor/               ← Bootstrap, Bootstrap Icons, Chart.js (local)
└── docs/
    ├── ARCHITECTURE_AND_VIVA.md
    └── screenshots/
```

### Database design

```
User ─1───*─ Project ─1───*─ Expenditure
                │  │
                │  └─1───*─ ProgressUpdate
                └─1───*─ Anomaly *───0..1─ Expenditure
```

All relationships are ForeignKeys (One-to-Many). Deleting a project **cascades** to its expenditure, progress
updates and anomalies. Deleting a user keeps their records (`SET_NULL`).

---

## 6. URL map

| URL | Page |
|---|---|
| `/` | Dashboard |
| `/reports/` | Reports |
| `/accounts/login/`, `/accounts/logout/`, `/accounts/profile/` | Authentication |
| `/projects/`, `/projects/add/`, `/projects/<id>/`, `/projects/<id>/edit/`, `/projects/<id>/delete/`, `/projects/<id>/progress/` | Projects |
| `/finance/expenditures/`, `…/add/`, `…/<id>/edit/`, `…/<id>/delete/` | Expenditure |
| `/healthz/` | Health check (200 if the database answers, 503 otherwise; no login) |
| `/anomalies/`, `/anomalies/run/`, `/anomalies/<id>/`, `/anomalies/<id>/update/` | Anomalies |
| `/admin/` | Django admin panel |

> `/anomalies/run/` shows the rules on **GET**; detection only executes on **POST** (the *Run detection* button, or `python manage.py run_detection`). Opening the URL never runs it.

---

## 7. Testing

Run the automated tests:

```bash
python manage.py test
```

**Result when built: 86 tests, all passing, no warnings** (Django 5.2.19, Python 3.12, SQLite).

| App | Tests | What is covered |
|---|---:|---|
| anomalies | 22+ | Each rule (positive and negative cases, severity thresholds), no duplicate alerts on re-run, resolved-but-unfixed problems re-flagged, run/review/resolve permissions, remarks required, filtering |
| projects | 19 | Budget calculations, overdue logic, Indian currency filter, form validation (dates, budget, progress), login required, search/filter, create/update, Staff can't delete, cascade delete, progress update, session "recently viewed" |
| finance | 9 | Amount and date validation, recorded_by set, over-budget warning message, filtered totals, delete permissions |
| accounts | 7 | Login creates session, wrong password, `?next=` redirect, unsafe external redirect blocked, POST-only logout, role permissions, profile |
| dashboard | 4 | Dashboard totals and delayed count, empty database, reports, seed data produces the 16 expected anomalies (7 rules) |

In addition, the running server was crawled page by page as both users (every page returned 200 for the
Administrator; Staff received 403 on delete and run-detection, as designed; anonymous users were redirected to
login), and the screenshots in `docs/screenshots/` were captured from the running application.

**Note:** when a Staff user is blocked (403), Django's development server prints a "Forbidden (Permission denied)"
traceback in the terminal. This is normal logging, not an error in the project.

### Manual test checklist for your demo

- [ ] Log in as `staff`: Delete buttons and *Run detection* are hidden; visiting `/anomalies/run/` shows the 403 page
- [ ] Add a project with completion before start: an error appears under the date field
- [ ] Record expenditure of `-500` or a future date: rejected with a clear message
- [ ] Record a large expenditure on a project: a yellow over-budget warning appears
- [ ] Update progress to a lower value: rejected
- [ ] Log in as `admin`, run detection twice: the second run reports 0 new anomalies
- [ ] Open an anomaly, mark it resolved without remarks: rejected; with remarks: resolved and audit info shown
- [ ] Open two projects, return to the dashboard: they appear under "You viewed recently" (session)
- [ ] Reports → Print report: a clean printable page

---

## 8. Screenshots

| | |
|---|---|
| Login: `docs/screenshots/01_login.png` | Dashboard: `02_dashboard.png` |
| Project list: `03_project_list.png` | Project detail (budget overrun): `04_project_detail_overrun.png` |
| Form validation: `05_project_form_validation.png`, `06_expenditure_validation.png` | Expenditure list: `07_expenditure_list.png` |
| Anomaly list: `08_anomaly_list.png` | Anomaly detail and review: `09_anomaly_detail.png` |
| Detection results: `10_run_detection_result.png` | Reports: `11_reports.png` |
| Profiles: `12_profile_admin.png`, `14_profile_staff.png` | Staff blocked (403): `13_staff_403.png` |
| Mobile dashboard: `15_mobile_dashboard.png` | |

---

## 9. Troubleshooting

| Problem | Fix |
|---|---|
| `python` not recognised | Reinstall Python and tick "Add Python to PATH", or use `py` (Windows) / `python3` (macOS/Linux) |
| `No module named django` | The virtual environment isn't active. Run the activate command again |
| `no such table` error | Run `python manage.py migrate` |
| Login fails with demo accounts | Run `python manage.py seed_data` (it creates the users) |
| Port 8000 already in use | `python manage.py runserver 8080` and open http://127.0.0.1:8080/ |
| Want fresh demo data | `python manage.py seed_data --reset` |

---

## 9b. Production deployment

The defaults are for local development. With `DJANGO_DEBUG=False` the app **refuses to start** unless
`DJANGO_SECRET_KEY` (not the `django-insecure-` default) and `ALLOWED_HOSTS` are set, and it turns on HTTPS
redirect, HSTS, secure cookies and `SECURE_PROXY_SSL_HEADER` (the app must sit behind a TLS-terminating proxy
that sends `X-Forwarded-Proto`).

| Variable | Purpose |
|---|---|
| `DJANGO_DEBUG` | `False` in production |
| `DJANGO_SECRET_KEY` | Long random secret (50+ chars, otherwise `check --deploy` warns) |
| `ALLOWED_HOSTS` | Comma-separated hostnames |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated origins, e.g. `https://mplad.example.com` |
| `POSTGRES_DB` (+ `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`) | Use PostgreSQL instead of SQLite |

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput     # WhiteNoise serves these, hashed and compressed
python manage.py createsuperuser             # do NOT run seed_data in production
python manage.py setup_roles
gunicorn mplad_monitor.wsgi --bind 0.0.0.0:8000
python manage.py check --deploy              # should report no issues
```

`/healthz/` is exempt from the HTTPS redirect so load-balancer probes work over plain HTTP. Uploaded bills live in
`MEDIA_ROOT` and are only served by Django when `DEBUG=True`; serve `/media/` from your web server or object storage
in production.

---

## 10. Limitations and future scope

The engine uses fixed thresholds rather than learned patterns; the data is fictional; there are no
email-based scheduled detection runs. Future work could add a statistical/ML model trained on real
labelled data, OCR for uploaded bills, scheduled detection and write endpoints for the API.

See **docs/ARCHITECTURE_AND_VIVA.md** for the architecture explanation, the Django concepts used and viva questions.
