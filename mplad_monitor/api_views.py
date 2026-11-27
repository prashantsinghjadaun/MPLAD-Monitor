"""Read-only JSON API views for projects, anomalies, and dashboard summary."""

from decimal import Decimal

from django.contrib.auth.decorators import login_required, permission_required
from django.db import connection
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET

from anomalies.models import Anomaly
from dashboard.views import percent
from finance.models import Expenditure
from projects.models import Project


@require_GET
def healthz(request):
    """Liveness/readiness probe: 200 if the database answers, 503 otherwise. No login needed."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok", "database": "ok"})


@require_GET
@login_required
@permission_required("projects.view_project", raise_exception=True)
def api_projects(request):
    projects = Project.objects.annotate(total_spent=Sum("expenditures__amount"))

    q = request.GET.get("q", "").strip()
    state = request.GET.get("state", "").strip()
    status = request.GET.get("status", "").strip()

    if q:
        projects = projects.filter(
            Q(name__icontains=q) | Q(location__icontains=q)
            | Q(district__icontains=q) | Q(implementing_agency__icontains=q)
        )
    if state:
        projects = projects.filter(state=state)
    if status == "OVERDUE":
        projects = projects.exclude(status=Project.STATUS_COMPLETED).filter(
            expected_completion_date__lt=timezone.localdate()
        )
    elif status:
        projects = projects.filter(status=status)

    results = []
    for p in projects:
        spent = p.total_spent or Decimal("0")
        util = round(float(spent / p.allocated_budget * 100), 1) if p.allocated_budget else 0.0
        results.append({
            "id": p.pk,
            "name": p.name,
            "location": p.location,
            "district": p.district,
            "state": p.state,
            "implementing_agency": p.implementing_agency,
            "allocated_budget": float(p.allocated_budget),
            "total_spent": float(spent),
            "utilization_percentage": util,
            "progress_percentage": p.progress_percentage,
            "status": p.status,
            "status_display": p.get_status_display(),
            "start_date": p.start_date.isoformat(),
            "expected_completion_date": p.expected_completion_date.isoformat(),
            "is_overdue": p.is_overdue(),
        })
    return JsonResponse({"count": len(results), "results": results})


@require_GET
@login_required
@permission_required("anomalies.view_anomaly", raise_exception=True)
def api_anomalies(request):
    anomalies = Anomaly.objects.select_related("project", "expenditure")

    for field in ("severity", "status", "anomaly_type"):
        value = request.GET.get(field, "").strip()
        if value:
            anomalies = anomalies.filter(**{field: value})

    results = [
        {
            "id": a.pk,
            "project_id": a.project_id,
            "project_name": a.project.name,
            "expenditure_id": a.expenditure_id,
            "anomaly_type": a.anomaly_type,
            "anomaly_type_display": a.get_anomaly_type_display(),
            "severity": a.severity,
            "status": a.status,
            "description": a.description,
            "detected_at": a.detected_at.isoformat(),
        }
        for a in anomalies
    ]
    return JsonResponse({"count": len(results), "results": results})


@require_GET
@login_required
@permission_required("projects.view_project", raise_exception=True)
def api_dashboard_summary(request):
    today = timezone.localdate()
    total_projects = Project.objects.count()
    status_counts = {
        row["status"]: row["total"]
        for row in Project.objects.values("status").annotate(total=Count("id"))
    }
    delayed_projects = (
        Project.objects.exclude(status=Project.STATUS_COMPLETED)
        .filter(expected_completion_date__lt=today)
        .count()
    )

    total_allocated = Project.objects.aggregate(total=Sum("allocated_budget"))["total"] or Decimal("0")
    total_spent = Expenditure.objects.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    remaining = total_allocated - total_spent

    pending = Anomaly.objects.filter(status=Anomaly.STATUS_PENDING)
    severity_counts = {
        row["severity"]: row["total"]
        for row in pending.values("severity").annotate(total=Count("id"))
    }

    return JsonResponse({
        "total_projects": total_projects,
        "ongoing_projects": status_counts.get(Project.STATUS_ONGOING, 0),
        "completed_projects": status_counts.get(Project.STATUS_COMPLETED, 0),
        "delayed_projects": delayed_projects,
        "total_allocated": float(total_allocated),
        "total_spent": float(total_spent),
        "remaining_budget": float(remaining),
        "spent_percent": percent(total_spent, total_allocated),
        "pending_anomalies": {
            "total": pending.count(),
            "high": severity_counts.get(Anomaly.SEVERITY_HIGH, 0),
            "medium": severity_counts.get(Anomaly.SEVERITY_MEDIUM, 0),
            "low": severity_counts.get(Anomaly.SEVERITY_LOW, 0),
        },
    })
