"""Views for viewing, reviewing and resolving anomalies, and running the rule engine."""

import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from mplad_monitor.utils import paginate

from . import detection
from .forms import AnomalyFilterForm, DetectionSettingsForm, ReviewForm
from .models import Anomaly, DetectionSettings


def _filtered_anomalies(request):
    anomalies = Anomaly.objects.select_related("project", "expenditure")
    filter_form = AnomalyFilterForm(request.GET or None)
    if filter_form.is_valid():
        for field in ["severity", "status", "anomaly_type"]:
            value = filter_form.cleaned_data.get(field)
            if value:
                anomalies = anomalies.filter(**{field: value})
    return anomalies, filter_form


@login_required
@permission_required("anomalies.view_anomaly", raise_exception=True)
def anomaly_list(request):
    anomalies, filter_form = _filtered_anomalies(request)

    # Counts for the summary strip at the top of the page
    status_counts = {row["status"]: row["total"]
                     for row in Anomaly.objects.values("status").annotate(total=Count("id"))}

    page_obj, query_string = paginate(request, anomalies, per_page=12)
    context = {
        "filter_form": filter_form,
        "page_obj": page_obj,
        "query_string": query_string,
        "result_count": anomalies.count(),
        "pending_total": status_counts.get(Anomaly.STATUS_PENDING, 0),
        "reviewed_total": status_counts.get(Anomaly.STATUS_REVIEWED, 0),
        "resolved_total": status_counts.get(Anomaly.STATUS_RESOLVED, 0),
    }
    return render(request, "anomalies/anomaly_list.html", context)


@login_required
@permission_required("anomalies.view_anomaly", raise_exception=True)
def anomaly_export_csv(request):
    anomalies, _ = _filtered_anomalies(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="anomalies.csv"'

    writer = csv.writer(response)
    writer.writerow(["ID", "Type", "Project", "Severity", "Status", "Description", "Detected At", "Reviewed By", "Remarks"])
    for a in anomalies:
        writer.writerow([
            a.pk,
            a.get_anomaly_type_display(),
            a.project.name,
            a.get_severity_display(),
            a.get_status_display(),
            a.description,
            a.detected_at.strftime("%Y-%m-%d %H:%M"),
            a.reviewed_by.username if a.reviewed_by else "",
            a.review_remarks,
        ])
    return response


@login_required
@permission_required("anomalies.view_anomaly", raise_exception=True)
def anomaly_detail(request, pk):
    anomaly = get_object_or_404(Anomaly.objects.select_related("project", "expenditure", "reviewed_by"), pk=pk)
    context = {
        "anomaly": anomaly,
        "form": ReviewForm(initial={"remarks": anomaly.review_remarks}),
        "related": anomaly.project.anomalies.exclude(pk=anomaly.pk)[:5],
    }
    return render(request, "anomalies/anomaly_detail.html", context)


@login_required
@require_POST
def anomaly_update_status(request, pk):
    """
    Handles both buttons on the detail page:
      action = "review"  -> needs anomalies.review_anomaly  (Staff and Administrators)
      action = "resolve" -> needs anomalies.resolve_anomaly (Administrators only)
    """
    anomaly = get_object_or_404(Anomaly, pk=pk)
    action = request.POST.get("action")

    if action == "review":
        required_permission, new_status = "anomalies.review_anomaly", Anomaly.STATUS_REVIEWED
    elif action == "resolve":
        required_permission, new_status = "anomalies.resolve_anomaly", Anomaly.STATUS_RESOLVED
    else:
        messages.error(request, "Unknown action.")
        return redirect("anomalies:detail", pk=pk)

    if not request.user.has_perm(required_permission):
        raise PermissionDenied   # shows our 403.html page

    form = ReviewForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Add review remarks before changing the status.")
        return redirect("anomalies:detail", pk=pk)

    anomaly.status = new_status
    anomaly.review_remarks = form.cleaned_data["remarks"]
    anomaly.reviewed_by = request.user
    anomaly.reviewed_at = timezone.now()
    anomaly.save()

    messages.success(request, f"Anomaly marked as {anomaly.get_status_display()}.")
    return redirect("anomalies:detail", pk=pk)


@login_required
@permission_required("anomalies.run_detection", raise_exception=True)
def run_detection(request):
    """GET shows the rules and a Run button. POST runs the engine and shows the results."""
    settings_obj = DetectionSettings.load()
    summary = None
    if request.method == "POST":
        summary = detection.run_all_rules(settings_obj=settings_obj)

        # Session example: remember when detection was last run (shown on the dashboard)
        request.session["last_detection"] = {
            "time": timezone.localtime().strftime("%d %b %Y, %I:%M %p"),
            "new_count": summary["total"],
        }

        if summary["total"]:
            messages.warning(request, f"Detection finished: {summary['total']} new potential anomalies need review.")
        else:
            messages.success(request, "Detection finished: no new anomalies. Open issues are not duplicated.")

    context = {
        "summary": summary,
        "thresholds": {
            "overdue_medium": settings_obj.overdue_medium_days,
            "overdue_high": settings_obj.overdue_high_days,
            "gap_medium": settings_obj.utilization_gap_medium,
            "gap_high": settings_obj.utilization_gap_high,
            "outlier_z_threshold": settings_obj.outlier_z_threshold,
            "outlier_median_multiplier": settings_obj.outlier_median_multiplier,
        },
    }
    return render(request, "anomalies/run_detection.html", context)


@login_required
@permission_required("anomalies.change_detectionsettings", raise_exception=True)
def detection_settings(request):
    """Allow Administrators to configure anomaly detection thresholds."""
    settings_obj = DetectionSettings.load()
    if request.method == "POST":
        form = DetectionSettingsForm(request.POST, instance=settings_obj)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.updated_by = request.user
            obj.save()
            messages.success(request, "Detection thresholds were updated.")
            return redirect("anomalies:run")
    else:
        form = DetectionSettingsForm(instance=settings_obj)
    return render(
        request,
        "anomalies/detection_settings.html",
        {"form": form, "settings_obj": settings_obj},
    )
