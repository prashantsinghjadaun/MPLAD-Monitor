"""
Rule-based Anomaly Detection Engine
===================================

This file contains SIX simple, transparent rules. Each rule is a normal Python
function that looks at the data with Django ORM queries and creates Anomaly
records for anything suspicious.

Why rules instead of machine learning?
  * Every result can be explained ("spending is 112% of the budget").
  * No training data is needed.
  * A reviewer can see exactly which threshold was crossed.

IMPORTANT: An anomaly means "Requires Verification". It is never proof of fraud.

How to run it:
  * Click "Run detection" on the Anomalies page (Administrators only), or
  * python manage.py shell  ->  from anomalies.detection import run_all_rules; run_all_rules()
"""

import statistics

from django.conf import settings as conf_settings
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.db.models import Count, Sum
from django.utils import timezone

from finance.models import Expenditure
from projects.models import Project
from projects.templatetags.mplad_extras import inr

from .models import Anomaly, DetectionSettings

# ---------------------------------------------------------------------------
# Default thresholds (overridden by DetectionSettings in the database).
# ---------------------------------------------------------------------------
OVERDUE_MEDIUM_DAYS = 30        # overdue by more than 30 days  -> Medium
OVERDUE_HIGH_DAYS = 90          # overdue by more than 90 days  -> High
UTILIZATION_GAP_MEDIUM = 30     # money spent is 30+ points ahead of work done -> Medium
UTILIZATION_GAP_HIGH = 50       # money spent is 50+ points ahead of work done -> High


def create_anomaly(project, anomaly_type, description, severity, expenditure=None):
    """
    Save a new anomaly, unless the same problem is already open.

    "Open" means Pending or Reviewed. This stops the engine from creating the
    same alert again every time detection is run.
    Returns True if a new anomaly was created, otherwise False.
    """
    already_open = (
        Anomaly.objects.filter(project=project, anomaly_type=anomaly_type, expenditure=expenditure)
        .exclude(status=Anomaly.STATUS_RESOLVED)
        .exists()
    )
    if already_open:
        return False

    Anomaly.objects.create(
        project=project,
        expenditure=expenditure,
        anomaly_type=anomaly_type,
        description=description,
        severity=severity,
    )
    return True


# ---------------------------------------------------------------------------
# Rule 1: Budget Overrun
# ---------------------------------------------------------------------------
def check_budget_overrun():
    """Total expenditure of a project is greater than its allocated budget."""
    created = 0
    # annotate() adds a calculated "total_spent" value to every project
    projects = Project.objects.annotate(total_spent=Sum("expenditures__amount"))

    for project in projects:
        spent = project.total_spent or 0
        if spent > project.allocated_budget:
            excess = spent - project.allocated_budget
            percent = round(float(spent / project.allocated_budget * 100), 1)
            description = (
                f"Total expenditure of {inr(spent)} is {percent}% of the allocated budget "
                f"of {inr(project.allocated_budget)}, exceeding it by {inr(excess)}. "
                f"Requires verification of sanction orders and bills."
            )
            if create_anomaly(project, Anomaly.TYPE_BUDGET_OVERRUN, description, Anomaly.SEVERITY_HIGH):
                created += 1
    return created


# ---------------------------------------------------------------------------
# Rule 2: Potential Duplicate Records
# ---------------------------------------------------------------------------
def check_duplicate_expenditures():
    """
    Two checks:
      a) The same bill number is used more than once in one project (High).
      b) Same project, same amount, same date and same vendor (Medium).
    The first record of each group is treated as the original; the later
    records are flagged as possible duplicates.
    """
    created = 0

    # a) Same bill number repeated within a project
    repeated_bills = (
        Expenditure.objects.exclude(bill_number="")
        .values("project", "bill_number")
        .annotate(record_count=Count("id"))
        .filter(record_count__gt=1)
    )
    for group in repeated_bills:
        records = Expenditure.objects.filter(
            project_id=group["project"], bill_number=group["bill_number"]
        ).order_by("id")
        original = records.first()
        for record in records[1:]:
            description = (
                f"Bill number '{record.bill_number}' ({inr(record.amount)}, {record.vendor_name}) "
                f"was already recorded on {original.expenditure_date:%d %b %Y} for {inr(original.amount)}. "
                f"The same bill may have been entered twice."
            )
            if create_anomaly(record.project, Anomaly.TYPE_DUPLICATE, description,
                              Anomaly.SEVERITY_HIGH, expenditure=record):
                created += 1

    # b) Same amount, date and vendor within a project
    repeated_payments = (
        Expenditure.objects.values("project", "amount", "expenditure_date", "vendor_name")
        .annotate(record_count=Count("id"))
        .filter(record_count__gt=1)
    )
    for group in repeated_payments:
        records = Expenditure.objects.filter(
            project_id=group["project"],
            amount=group["amount"],
            expenditure_date=group["expenditure_date"],
            vendor_name=group["vendor_name"],
        ).order_by("id")
        for record in records[1:]:
            description = (
                f"A payment of {inr(record.amount)} to {record.vendor_name} on "
                f"{record.expenditure_date:%d %b %Y} appears more than once for this project "
                f"(bill '{record.bill_number}'). Requires verification."
            )
            if create_anomaly(record.project, Anomaly.TYPE_DUPLICATE, description,
                              Anomaly.SEVERITY_MEDIUM, expenditure=record):
                created += 1

    return created


# ---------------------------------------------------------------------------
# Rule 3: Overdue Projects
# ---------------------------------------------------------------------------
def check_overdue_projects(settings_obj=None):
    """Deadline has passed and the project is not marked Completed."""
    settings_obj = settings_obj or DetectionSettings.load()
    created = 0
    today = timezone.localdate()
    overdue_projects = Project.objects.exclude(status=Project.STATUS_COMPLETED).filter(
        expected_completion_date__lt=today
    )

    for project in overdue_projects:
        days_late = (today - project.expected_completion_date).days
        if days_late > settings_obj.overdue_high_days:
            severity = Anomaly.SEVERITY_HIGH
        elif days_late > settings_obj.overdue_medium_days:
            severity = Anomaly.SEVERITY_MEDIUM
        else:
            severity = Anomaly.SEVERITY_LOW

        description = (
            f"Expected completion date was {project.expected_completion_date:%d %b %Y}. "
            f"The project is {days_late} days overdue with {project.progress_percentage}% progress "
            f"and status '{project.get_status_display()}'."
        )
        if create_anomaly(project, Anomaly.TYPE_OVERDUE, description, severity):
            created += 1
    return created


# ---------------------------------------------------------------------------
# Rule 4: Invalid Expenditure
# ---------------------------------------------------------------------------
def check_invalid_expenditures():
    """Amount is zero or negative, date is in the future, or date is before the project started."""
    created = 0
    today = timezone.localdate()

    # select_related loads the related project in the same query (faster)
    for record in Expenditure.objects.select_related("project"):
        problems = []
        if record.amount <= 0:
            problems.append(f"the amount {inr(record.amount)} is zero or negative")
        if record.expenditure_date > today:
            problems.append(f"the date {record.expenditure_date:%d %b %Y} is in the future")
        if record.expenditure_date < record.project.start_date:
            problems.append(
                f"the date {record.expenditure_date:%d %b %Y} is before the project start date "
                f"({record.project.start_date:%d %b %Y})"
            )

        if problems:
            description = (
                f"Expenditure with bill '{record.bill_number}' from {record.vendor_name} is invalid: "
                + "; ".join(problems) + "."
            )
            if create_anomaly(record.project, Anomaly.TYPE_INVALID_EXPENDITURE, description,
                              Anomaly.SEVERITY_HIGH, expenditure=record):
                created += 1
    return created


# ---------------------------------------------------------------------------
# Rule 5: Inconsistent Data
# ---------------------------------------------------------------------------
def check_inconsistent_data():
    """Missing or conflicting information within a single project."""
    created = 0
    projects = Project.objects.annotate(expenditure_count=Count("expenditures"))

    for project in projects:
        problems = []

        if project.expected_completion_date < project.start_date:
            problems.append("expected completion date is before the start date")
        if project.actual_completion_date and project.actual_completion_date < project.start_date:
            problems.append("actual completion date is before the start date")
        if project.status == Project.STATUS_COMPLETED and project.progress_percentage < 100:
            problems.append(f"status is Completed but progress is only {project.progress_percentage}%")
        if project.status == Project.STATUS_COMPLETED and not project.actual_completion_date:
            problems.append("status is Completed but no actual completion date is recorded")
        if project.progress_percentage == 100 and project.status != Project.STATUS_COMPLETED:
            problems.append(f"progress is 100% but status is '{project.get_status_display()}'")
        if project.status == Project.STATUS_NOT_STARTED and project.expenditure_count > 0:
            problems.append(
                f"status is Not Started but {project.expenditure_count} expenditure record(s) exist"
            )
        if not project.description.strip() or not project.implementing_agency.strip():
            problems.append("description or implementing agency is missing")

        if problems:
            description = "Conflicting project information: " + "; ".join(problems) + "."
            if create_anomaly(project, Anomaly.TYPE_INCONSISTENT_DATA, description, Anomaly.SEVERITY_MEDIUM):
                created += 1
    return created


# ---------------------------------------------------------------------------
# Rule 6: Suspicious Utilization
# ---------------------------------------------------------------------------
def check_suspicious_utilization(settings_obj=None):
    """
    Money spent is far ahead of physical work done.
    Example: 85% of the budget spent but only 25% of the work completed.
    gap = utilization % - progress %
    """
    settings_obj = settings_obj or DetectionSettings.load()
    created = 0
    for project in Project.objects.all():
        utilization = project.utilization_percentage()
        gap = utilization - project.progress_percentage

        if gap > settings_obj.utilization_gap_high:
            severity = Anomaly.SEVERITY_HIGH
        elif gap > settings_obj.utilization_gap_medium:
            severity = Anomaly.SEVERITY_MEDIUM
        else:
            continue  # spending matches progress closely enough

        description = (
            f"{utilization}% of the budget has been spent but physical progress is only "
            f"{project.progress_percentage}% (a gap of {round(gap, 1)} percentage points). "
            f"Spending may be running ahead of actual work."
        )
        if create_anomaly(project, Anomaly.TYPE_SUSPICIOUS_UTILIZATION, description, severity):
            created += 1
    return created


# ---------------------------------------------------------------------------
# Rule 7: Statistical Outlier
# ---------------------------------------------------------------------------
def check_statistical_outliers(settings_obj=None):
    """
    Flag expenditures whose amount is a statistical outlier within the same category
    (z-score > threshold AND >= multiplier * category median).
    Requires at least 4 positive expenditures in the category for meaningful stats.
    """
    settings_obj = settings_obj or DetectionSettings.load()
    created = 0

    by_category = {}
    for record in Expenditure.objects.select_related("project").filter(amount__gt=0):
        by_category.setdefault(record.category, []).append(record)

    for records in by_category.values():
        if len(records) < 4:
            continue
        amounts = [float(r.amount) for r in records]
        cat_mean = statistics.mean(amounts)
        cat_stdev = statistics.stdev(amounts)
        cat_median = statistics.median(amounts)
        if cat_stdev == 0 or cat_median <= 0:
            continue

        for record in records:
            amt = float(record.amount)
            z_score = (amt - cat_mean) / cat_stdev
            median_ratio = amt / cat_median
            if z_score > settings_obj.outlier_z_threshold and median_ratio >= settings_obj.outlier_median_multiplier:
                severity = (
                    Anomaly.SEVERITY_HIGH
                    if z_score > settings_obj.outlier_z_threshold + 1.5
                    else Anomaly.SEVERITY_MEDIUM
                )
                description = (
                    f"Expenditure of {inr(record.amount)} (bill '{record.bill_number}', {record.vendor_name}) "
                    f"in category '{record.get_category_display()}' is {median_ratio:.1f}x the category median "
                    f"({inr(cat_median)}) with a z-score of {z_score:.2f}. Requires verification of supporting bills."
                )
                if create_anomaly(
                    record.project,
                    Anomaly.TYPE_STATISTICAL_OUTLIER,
                    description,
                    severity,
                    expenditure=record,
                ):
                    created += 1
    return created


def notify_admins_of_high_anomalies(new_high_anomalies):
    """Send an email alert to active Administrators when new HIGH severity anomalies are created."""
    if not new_high_anomalies:
        return 0
    recipients = list(
        User.objects.filter(groups__name="Administrator", is_active=True)
        .exclude(email="")
        .values_list("email", flat=True)
        .distinct()
    )
    if not recipients:
        return 0

    lines = [
        f"- [{a.get_anomaly_type_display()}] {a.project.name}: {a.description}"
        for a in new_high_anomalies
    ]
    body = (
        f"{len(new_high_anomalies)} new HIGH severity anomaly(ies) were flagged by MPLAD Monitor "
        f"and require human verification:\n\n" + "\n".join(lines)
    )
    send_mail(
        subject=f"[MPLAD Monitor] {len(new_high_anomalies)} High-Severity Anomaly Alert(s)",
        message=body,
        from_email=conf_settings.DEFAULT_FROM_EMAIL,
        recipient_list=recipients,
        fail_silently=True,
    )
    return len(recipients)


# ---------------------------------------------------------------------------
# Run everything
# ---------------------------------------------------------------------------
def run_all_rules(settings_obj=None, notify=True):
    """
    Run all seven rules and return a summary like:
    {"results": [("Budget Overrun", 2), ...], "total": 9, "high_alerts": 3}
    """
    settings_obj = settings_obj or DetectionSettings.load()
    before_ids = set(Anomaly.objects.values_list("id", flat=True))

    results = [
        ("Budget Overrun", check_budget_overrun()),
        ("Potential Duplicate Records", check_duplicate_expenditures()),
        ("Overdue Projects", check_overdue_projects(settings_obj)),
        ("Invalid Expenditure", check_invalid_expenditures()),
        ("Inconsistent Data", check_inconsistent_data()),
        ("Suspicious Utilization", check_suspicious_utilization(settings_obj)),
        ("Statistical Outliers", check_statistical_outliers(settings_obj)),
    ]
    total = sum(count for _, count in results)

    new_high = list(
        Anomaly.objects.select_related("project")
        .filter(severity=Anomaly.SEVERITY_HIGH)
        .exclude(id__in=before_ids)
    )
    if notify and new_high:
        notify_admins_of_high_anomalies(new_high)

    return {"results": results, "total": total, "high_alerts": len(new_high)}
