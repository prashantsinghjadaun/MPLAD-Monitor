# Architecture, Django Concepts and Viva Guide

## 1. Architecture in one picture

Django follows **MVT: Model – View – Template**.

```
Browser ──request──► urls.py ──► view function ──► Model / ORM ──► SQLite
   ▲                               │    │
   │                               │    └──► forms.py (validation)
   │                               │    └──► anomalies/detection.py (rules)
   └────────── HTML response ◄─── template (base.html + page template)
```

- **Model** (`models.py`): Python classes that describe database tables.
- **View** (`views.py`): Python functions that receive a request, use models and forms, and return a response.
- **Template** (`templates/`): HTML with Django tags that display the data.
- **URLconf** (`urls.py`): maps a web address to a view.

### How one request flows (example: opening a project)

1. The browser asks for `/projects/33/`.
2. `mplad_monitor/urls.py` sends anything starting with `projects/` to `projects/urls.py`.
3. `path("<int:pk>/", views.project_detail)` captures `33` as `pk`.
4. `@login_required` checks the session; `@permission_required("projects.view_project")` checks the role.
5. The view calls `get_object_or_404(Project, pk=33)` and the model methods `total_expenditure()`,
   `utilization_percentage()`, which use the ORM `aggregate(Sum(...))`.
6. The view saves the id in `request.session["recently_viewed"]`.
7. `render()` fills `project_detail.html`, which `{% extends "base.html" %}`.
8. The HTML goes back to the browser.

### Why five apps?

Each app has one responsibility, so code is easy to find and explain:
`accounts` (who you are), `projects` (what is being built), `finance` (money), `anomalies` (what looks wrong),
`dashboard` (summaries). `dashboard` has no models; it only reads other apps' data.

---

## 2. Django concepts and where they are used

| Concept | Where in the project | How to explain it |
|---|---|---|
| Project vs app | `mplad_monitor/` is the project; five apps in `INSTALLED_APPS` | A project is the whole website; apps are reusable feature modules |
| Settings | `mplad_monitor/settings.py` | One place for database, apps, templates, static files, time zone, login URLs |
| URL routing and `include()` | `mplad_monitor/urls.py` + each `app/urls.py` | Root URLs delegate to apps; `app_name` gives namespaces like `projects:detail` |
| Path converters | `<int:pk>` in `projects/urls.py` | Captures a number from the URL and passes it to the view |
| Function-based views | every `views.py` | A function: request in, response out |
| Template inheritance | `templates/base.html`, `{% extends %}`, `{% block %}` | Common layout written once; pages fill in blocks |
| Template tags and filters | `{% for %}`, `{% if %}`, `{% url %}`, `|date`, `|pluralize`, `{% widthratio %}` | Logic and formatting in templates |
| Custom template filter | `projects/templatetags/mplad_extras.py` (`|inr` → ₹12,50,000) | Our own filter, registered with `@register.filter` |
| `{% include %}` partials | `templates/partials/` | Reuse small pieces such as the navbar and pagination |
| Static files | `static/`, `{% load static %}`, `STATICFILES_DIRS` | CSS, JS, fonts and images served by Django in development |
| Models and fields | `Project`, `ProgressUpdate`, `Expenditure`, `Anomaly` | Each class is a table; each attribute is a column |
| Choices | `status`, `severity`, `anomaly_type` | Limits a field to fixed values; `get_status_display()` shows the label |
| ForeignKey, `on_delete`, `related_name` | `Expenditure.project`, `Anomaly.expenditure` | One-to-Many; `CASCADE` deletes children, `SET_NULL` keeps them |
| Model methods | `Project.total_expenditure()`, `is_overdue()` | Calculated values are not stored, so they never go out of sync |
| Migrations | `*/migrations/0001_initial.py` | `makemigrations` writes the change; `migrate` applies it to SQLite |
| Admin panel | each `admin.py` with `list_display`, `list_filter`, `search_fields`, inline | Ready-made data management screens |
| ORM QuerySets | `filter()`, `exclude()`, `order_by()`, `values()`, `distinct()` | Python instead of SQL |
| Field lookups | `__icontains`, `__lt`, `__gt`, `__in`, `project__state` | Conditions and following relationships |
| Q objects | search in `projects/views.py` | OR conditions across several fields |
| Aggregation | `aggregate(Sum)`, `annotate(Count, Sum)`, `Count(filter=Q(...))` | Totals for dashboard, reports and the rule engine |
| `select_related` | expenditure and anomaly lists | Loads related rows in one query (performance) |
| Forms and ModelForms | `ProjectForm`, `ExpenditureForm`, `ProgressUpdateForm` (ModelForms); `LoginForm`, filter forms (Forms) | ModelForm builds fields from a model; Form is for data not saved directly |
| Validation | `clean_amount()` (one field), `clean()` (several fields), model validators | Server-side checks; errors are shown under each field |
| `form.save(commit=False)` | `project_create`, `expenditure_create` | Fill in `created_by` before saving |
| CSRF protection | `{% csrf_token %}` in every POST form, `CsrfViewMiddleware` | Stops other websites submitting forms as the user |
| Messages framework | `messages.success/warning/error`, `partials/_messages.html` | One-time notices after an action |
| Authentication | `authenticate()`, `login()`, `logout()` in `accounts/views.py` | Passwords are stored hashed; login stores the user id in the session |
| Sessions | `login_time`, `recently_viewed`, `last_detection`, `set_expiry(0)` | Per-user data kept on the server between requests |
| Groups and permissions | `setup_roles` command; custom permissions in `Anomaly.Meta.permissions` | Roles are groups; permissions are attached to groups |
| Access control | `@login_required`, `@permission_required(..., raise_exception=True)`, `{% if perms.x.y %}`, `PermissionDenied` | Protects views and hides buttons; 403 page shown |
| Context processor | `dashboard/context_processors.py` | Adds the pending-anomaly badge to every page |
| Pagination | `mplad_monitor/utils.py`, `partials/_pagination.html` | Splits long lists; keeps filters in the URL |
| `json_script` | dashboard charts | Safely passes Python data to JavaScript |
| Custom management commands | `setup_roles`, `seed_data` | Our own `python manage.py ...` commands |
| Testing | `tests.py` in each app, `TestCase`, test `Client` | 61 automated tests on a temporary test database |

---

## 3. The anomaly engine, explained simply

`anomalies/detection.py` has one function per rule. Each function queries the database, decides if something is
wrong, and calls `create_anomaly(...)`.

| Rule | Condition | Severity |
|---|---|---|
| Budget overrun | spent > allocated | High |
| Duplicate | same bill number twice in one project / same amount + date + vendor | High / Medium |
| Overdue | deadline passed and not Completed | Low (≤30 days), Medium (31–90), High (>90) |
| Invalid expenditure | amount ≤ 0, future date, or before project start | High |
| Inconsistent data | e.g. Completed but progress < 100, Not Started but money spent | Medium |
| Suspicious utilization | budget used % − progress % > 30 (High if > 50) | Medium / High |

**No duplicate alerts:** `create_anomaly` first checks whether the same type of problem is already *open*
(Pending or Reviewed) for the same project and expenditure.

**Why can invalid expenditure exist if the form blocks it?** The form *prevents* bad data typed into the website.
The engine *detects* bad data that arrived another way: imported records, the shell, old data entered before a rule
existed. Prevention and detection are separate layers, as in real audit systems.

**Why "AI-powered"?** This is a rule-based expert system, which is a classic branch of AI: knowledge from auditors
is written as explicit rules. It is transparent, needs no training data, and every alert explains itself. It is not
machine learning, and the project does not claim it is.

---

## 4. Likely viva questions and answers

**Q1. What is MVT and how is it different from MVC?**
Model = data, View = logic, Template = presentation. Django's "View" plays the role of MVC's controller, and the
framework itself handles routing.

**Q2. What happens when you run `makemigrations` and `migrate`?**
`makemigrations` compares models with the last migration and writes a new migration file. `migrate` runs those
files against the database to create or alter tables.

**Q3. Why `DecimalField` for money and not `FloatField`?**
Floats have rounding errors (0.1 + 0.2 ≠ 0.3). Decimal stores exact values, which is required for money.

**Q4. Explain `on_delete=CASCADE` vs `SET_NULL` in your project.**
Deleting a project deletes its expenditure, progress and anomalies (CASCADE), because they have no meaning without
it. Deleting a user keeps the projects they created and sets `created_by` to empty (SET_NULL).

**Q5. What does `related_name` do?**
It names the reverse relationship, so we can write `project.expenditures.all()` instead of `project.expenditure_set.all()`.

**Q6. Why aren't total spent and remaining budget stored in the database?**
They can be calculated from expenditure records. Storing them would risk the numbers going out of sync when a bill is
added, edited or deleted.

**Q7. Difference between `aggregate()` and `annotate()`?**
`aggregate()` returns one result for the whole QuerySet (total spending of all projects). `annotate()` adds a
calculated value to each row (total spending of each project).

**Q8. What is a ModelForm? How is it different from a Form?**
A ModelForm builds its fields from a model and can `save()` directly. A Form is defined manually and is used for data
not saved directly, like our login and filter forms.

**Q9. Where is validation done?**
`clean_<field>()` for one field (amount > 0), `clean()` for rules involving several fields (completion after start),
and model validators (budget ≥ 1, progress ≤ 100). Browser checks can be bypassed, so validation is server-side.

**Q10. What is CSRF and how does Django prevent it?**
Cross-Site Request Forgery tricks a logged-in user's browser into submitting a form to our site. Django puts a secret
token in each form (`{% csrf_token %}`) and the middleware rejects POST requests without the correct token.

**Q11. Why is logout a POST request?**
Logging out changes state. A GET link could be triggered by another site (e.g. an image tag); a POST needs a CSRF token.

**Q12. How does login work internally?**
`authenticate()` hashes the entered password and compares it with the stored hash. `login()` stores the user's id in
the session, and Django sends the browser a session cookie. On each request, the middleware reads the cookie and
attaches `request.user`.

**Q13. Where do you use sessions besides login?**
Login time (profile page), "Keep me signed in" (`set_expiry(0)`), recently viewed projects (dashboard) and the last
detection run summary.

**Q14. How are roles implemented?**
Two Django Groups created by `python manage.py setup_roles`. Permissions are attached to groups and users belong to
groups. Views check permissions with `@permission_required`; templates hide buttons with `{% if perms.app.code %}`.

**Q15. If a button is hidden, why also protect the view?**
A user can type the URL directly. Hiding is for usability; the decorator is the real security. Our tests confirm
Staff get a 403 even when posting directly.

**Q16. What are custom permissions?**
`Anomaly.Meta.permissions` adds `run_detection`, `review_anomaly` and `resolve_anomaly` on top of Django's default
add/change/delete/view permissions.

**Q17. What is a context processor?**
A function that adds variables to every template. Ours adds the pending-anomaly count shown in the navbar badge.

**Q18. How do you avoid the N+1 query problem?**
`select_related()` loads related objects in the same query, and `annotate(Sum(...))` calculates totals in the
database instead of one query per project.

**Q19. How does your duplicate detection work?**
`values("project", "bill_number").annotate(Count("id")).filter(record_count__gt=1)` groups expenditure by project and
bill number, and keeps groups with more than one record. The first record is treated as the original; later ones are
flagged.

**Q20. Why not label anomalies as fraud?**
A rule only shows that data looks unusual. There can be honest explanations: a typing error, a revised estimate or a
delayed progress update. A person must verify before any conclusion. That's why anomalies have Pending, Reviewed and
Resolved states with remarks.

**Q21. What happens if an anomaly is resolved but the data isn't fixed?**
The next detection run flags it again, because only open anomalies block a new one. This prevents problems from being
hidden by just clicking "Resolve".

**Q22. How would you improve the system?**
Learn thresholds from historical data, add a statistical model once labelled data exists, upload and OCR bills, run
detection automatically on a schedule, add email alerts, and deploy with PostgreSQL.

**Q23. How did you test the project?**
61 automated tests using Django's `TestCase` (a separate temporary database is created and destroyed) and the test
`Client`, which logs in and requests pages like a browser. Every rule has positive and negative tests.

**Q24. Why store Bootstrap and Chart.js locally instead of using a CDN?**
So the project works without internet in a lab or exam hall, and loads the same every time.

---

## 5. Suggested 5-minute demo script

1. Log in as **admin**. Explain the fund ledger, counts and charts on the dashboard.
2. Open **Projects**, search "road", filter by state, show the Overdue filter.
3. Open **Community Hall at Ward 7**: budget used 113%, linked Budget Overrun anomaly.
4. **Record expenditure** with amount `-500`: show the validation error. Then a valid one: success message.
5. **Anomalies** → filter High → open *Suspicious Utilization* → mark Reviewed with remarks.
6. **Run detection**: show the rule list, run it, explain why it reports 0 new (no duplicate alerts).
7. **Reports** → Print.
8. Sign out, log in as **staff**: no Delete buttons, `/anomalies/run/` shows 403, profile shows permissions.
9. Open `/admin/` as admin to show the admin panel.

Tip: run `python manage.py seed_data --reset --no-detect` before the viva if you want to run detection live and see
16 anomalies appear (14 planted + 2 statistical outliers).
