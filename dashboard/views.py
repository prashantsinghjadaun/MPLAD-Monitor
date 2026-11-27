"""
Dashboard and reports.

These views do not change any data. They only read and summarise it using
Django ORM aggregation: Count(), Sum(), aggregate() and annotate().
"""

import csv
from decimal import Decimal

from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from anomalies.models import Anomaly
from finance.models import Expenditure
from projects.models import Project


def percent(part, whole):
    if not whole:
        return 0
    return round(float(Decimal(part) / Decimal(whole) * 100), 1)


@login_required
def home(request):
    today = timezone.localdate()

    # ----- Project counts -----
    total_projects = Project.objects.count()
    status_counts = {row["status"]: row["total"]
                     for row in Project.objects.values("status").annotate(total=Count("id"))}
    delayed_projects = Project.objects.exclude(status=Project.STATUS_COMPLETED).filter(
        expected_completion_date__lt=today
    ).count()

    # ----- Money -----
    total_allocated = Project.objects.aggregate(total=Sum("allocated_budget"))["total"] or Decimal("0")
    total_spent = Expenditure.objects.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    remaining = total_allocated - total_spent

    # ----- Anomalies -----
    pending = Anomaly.objects.filter(status=Anomaly.STATUS_PENDING)
    severity_counts = {row["severity"]: row["total"]
                       for row in pending.values("severity").annotate(total=Count("id"))}

    # ----- Chart 1: project status distribution -----
    status_chart = {
        "labels": [label for _, label in Project.STATUS_CHOICES],
        "values": [status_counts.get(value, 0) for value, _ in Project.STATUS_CHOICES],
    }

    # ----- Chart 2: budget vs expenditure for the 8 largest projects -----
    largest = Project.objects.annotate(total_spent=Sum("expenditures__amount")).order_by("-allocated_budget")[:8]
    budget_chart = {
        "labels": [p.name if len(p.name) <= 28 else p.name[:26] + "…" for p in largest],
        "allocated": [round(float(p.allocated_budget) / 100000, 2) for p in largest],
        "spent": [round(float(p.total_spent or 0) / 100000, 2) for p in largest],
    }

    # ----- Session: recently viewed projects (stored by projects.views.project_detail) -----
    viewed_ids = request.session.get("recently_viewed", [])
    viewed_lookup = Project.objects.in_bulk(viewed_ids)
    recently_viewed = [viewed_lookup[pk] for pk in viewed_ids if pk in viewed_lookup]

    context = {
        "total_projects": total_projects,
        "ongoing_projects": status_counts.get(Project.STATUS_ONGOING, 0),
        "completed_projects": status_counts.get(Project.STATUS_COMPLETED, 0),
        "delayed_projects": delayed_projects,
        "total_allocated": total_allocated,
        "total_spent": total_spent,
        "remaining": remaining,
        "spent_percent": percent(total_spent, total_allocated),
        "pending_count": pending.count(),
        "high_count": severity_counts.get(Anomaly.SEVERITY_HIGH, 0),
        "medium_count": severity_counts.get(Anomaly.SEVERITY_MEDIUM, 0),
        "low_count": severity_counts.get(Anomaly.SEVERITY_LOW, 0),
        "status_chart": status_chart,
        "budget_chart": budget_chart,
        "recent_projects": Project.objects.all()[:5],
        "recent_anomalies": Anomaly.objects.select_related("project").filter(
            status=Anomaly.STATUS_PENDING)[:6],
        "recently_viewed": recently_viewed,
        "last_detection": request.session.get("last_detection"),
    }
    return render(request, "dashboard/dashboard.html", context)


def _state_summary(today):
    state_rows = (
        Project.objects.values("state")
        .annotate(
            project_count=Count("id"),
            budget=Sum("allocated_budget"),
            completed=Count("id", filter=Q(status=Project.STATUS_COMPLETED)),
            overdue=Count("id", filter=Q(expected_completion_date__lt=today)
                          & ~Q(status=Project.STATUS_COMPLETED)),
        )
        .order_by("state")
    )
    spent_by_state = {row["project__state"]: row["spent"]
                      for row in Expenditure.objects.values("project__state").annotate(spent=Sum("amount"))}
    state_summary = []
    for row in state_rows:
        spent = spent_by_state.get(row["state"]) or Decimal("0")
        row["spent"] = spent
        row["utilization"] = percent(spent, row["budget"])
        state_summary.append(row)
    return state_summary


@login_required
def reports(request):
    today = timezone.localdate()

    # ----- State-wise summary -----
    # Budget and spending are summed separately to avoid double counting
    # (joining projects with expenditures would repeat each project's budget).
    state_summary = _state_summary(today)

    # ----- Expenditure by category -----
    category_labels = dict(Expenditure.CATEGORY_CHOICES)
    grand_total = Expenditure.objects.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    category_summary = []
    for row in Expenditure.objects.values("category").annotate(total=Sum("amount"), entries=Count("id")).order_by("-total"):
        category_summary.append({
            "name": category_labels.get(row["category"], row["category"]),
            "total": row["total"],
            "entries": row["entries"],
            "share": percent(row["total"], grand_total),
        })

    # ----- Spending vs physical progress (largest gaps first) -----
    gap_rows = []
    for project in Project.objects.exclude(status=Project.STATUS_COMPLETED):
        utilization = project.utilization_percentage()
        gap_rows.append({
            "project": project,
            "utilization": utilization,
            "gap": round(utilization - project.progress_percentage, 1),
        })
    gap_rows.sort(key=lambda row: row["gap"], reverse=True)

    # ----- Anomalies by type and status -----
    anomaly_summary = []
    for value, label in Anomaly.TYPE_CHOICES:
        rows = Anomaly.objects.filter(anomaly_type=value)
        anomaly_summary.append({
            "label": label,
            "pending": rows.filter(status=Anomaly.STATUS_PENDING).count(),
            "reviewed": rows.filter(status=Anomaly.STATUS_REVIEWED).count(),
            "resolved": rows.filter(status=Anomaly.STATUS_RESOLVED).count(),
            "total": rows.count(),
        })

    context = {
        "state_summary": state_summary,
        "category_summary": category_summary,
        "grand_total": grand_total,
        "gap_rows": gap_rows[:10],
        "anomaly_summary": anomaly_summary,
        "generated_on": timezone.localtime(),
    }
    return render(request, "dashboard/reports.html", context)


@login_required
@permission_required("projects.view_project", raise_exception=True)
def reports_export_csv(request):
    today = timezone.localdate()
    state_summary = _state_summary(today)

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="state_reports.csv"'

    writer = csv.writer(response)
    writer.writerow(["State", "Projects", "Completed", "Overdue", "Allocated Budget", "Total Spent", "Utilization (%)"])
    for row in state_summary:
        writer.writerow([
            row["state"],
            row["project_count"],
            row["completed"],
            row["overdue"],
            str(row["budget"] or 0),
            str(row["spent"]),
            row["utilization"],
        ])
    return response
