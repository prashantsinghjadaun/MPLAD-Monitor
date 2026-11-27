"""
Views for project management (CRUD) and progress monitoring.

Every view is protected:
  @login_required      -> the user must be signed in
  @permission_required -> the user must have the Django permission (else 403 page)
"""

import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from mplad_monitor.utils import paginate

from .forms import ProgressUpdateForm, ProjectFilterForm, ProjectForm
from .models import Project

RECENTLY_VIEWED_LIMIT = 5


def _filtered_projects(request):
    # annotate() adds total spending to every project in ONE database query
    projects = Project.objects.annotate(total_spent=Sum("expenditures__amount")).order_by("-created_at", "-id")

    filter_form = ProjectFilterForm(request.GET or None)
    if filter_form.is_valid():
        q = filter_form.cleaned_data.get("q")
        state = filter_form.cleaned_data.get("state")
        status = filter_form.cleaned_data.get("status")

        if q:
            # Q objects allow OR conditions; icontains = case-insensitive "contains"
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

    return projects, filter_form


@login_required
@permission_required("projects.view_project", raise_exception=True)
def project_list(request):
    projects, filter_form = _filtered_projects(request)

    page_obj, query_string = paginate(request, projects, per_page=10)
    context = {
        "filter_form": filter_form,
        "page_obj": page_obj,
        "query_string": query_string,
        "result_count": projects.count(),
    }
    return render(request, "projects/project_list.html", context)


@login_required
@permission_required("projects.view_project", raise_exception=True)
def project_export_csv(request):
    projects, _ = _filtered_projects(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="projects.csv"'

    writer = csv.writer(response)
    writer.writerow([
        "ID", "Name", "Location", "District", "State", "Implementing Agency",
        "Allocated Budget", "Total Spent", "Progress (%)", "Status",
        "Start Date", "Expected Completion Date",
    ])
    for p in projects:
        writer.writerow([
            p.pk,
            p.name,
            p.location,
            p.district,
            p.state,
            p.implementing_agency,
            str(p.allocated_budget),
            str(p.total_spent or 0),
            p.progress_percentage,
            p.get_status_display(),
            p.start_date.strftime("%Y-%m-%d"),
            p.expected_completion_date.strftime("%Y-%m-%d"),
        ])
    return response


@login_required
@permission_required("projects.view_project", raise_exception=True)
def project_detail(request, pk):
    project = get_object_or_404(Project, pk=pk)

    # Session example: remember the last few projects this user opened
    recently_viewed = request.session.get("recently_viewed", [])
    if pk in recently_viewed:
        recently_viewed.remove(pk)
    recently_viewed.insert(0, pk)
    request.session["recently_viewed"] = recently_viewed[:RECENTLY_VIEWED_LIMIT]

    context = {
        "project": project,
        "expenditures": project.expenditures.select_related("recorded_by"),
        "progress_updates": project.progress_updates.select_related("updated_by"),
        "anomalies": project.anomalies.all(),
        "total_spent": project.total_expenditure(),
        "remaining": project.remaining_budget(),
        "utilization": project.utilization_percentage(),
    }
    return render(request, "projects/project_detail.html", context)


@login_required
@permission_required("projects.add_project", raise_exception=True)
def project_create(request):
    if request.method == "POST":
        form = ProjectForm(request.POST)
        if form.is_valid():
            project = form.save(commit=False)   # build the object but don't save yet
            project.created_by = request.user   # fill in a field that isn't on the form
            project.save()
            messages.success(request, f"Project “{project.name}” was added.")
            return redirect("projects:detail", pk=project.pk)
    else:
        form = ProjectForm()
    return render(request, "projects/project_form.html", {"form": form, "is_edit": False})


@login_required
@permission_required("projects.change_project", raise_exception=True)
def project_update(request, pk):
    project = get_object_or_404(Project, pk=pk)
    if request.method == "POST":
        # instance=project means "update this existing record" instead of creating a new one
        form = ProjectForm(request.POST, instance=project)
        if form.is_valid():
            form.save()
            messages.success(request, f"Project “{project.name}” was updated.")
            return redirect("projects:detail", pk=project.pk)
    else:
        form = ProjectForm(instance=project)
    return render(request, "projects/project_form.html", {"form": form, "is_edit": True, "project": project})


@login_required
@permission_required("projects.delete_project", raise_exception=True)
def project_delete(request, pk):
    project = get_object_or_404(Project, pk=pk)
    if request.method == "POST":
        name = project.name
        project.delete()   # CASCADE also deletes its expenditures, progress updates and anomalies
        messages.success(request, f"Project “{name}” and its related records were deleted.")
        return redirect("projects:list")

    context = {
        "project": project,
        "expenditure_count": project.expenditures.count(),
        "anomaly_count": project.anomalies.count(),
        "progress_count": project.progress_updates.count(),
    }
    return render(request, "projects/project_confirm_delete.html", context)


@login_required
@permission_required("projects.add_progressupdate", raise_exception=True)
def progress_update_create(request, pk):
    project = get_object_or_404(Project, pk=pk)

    if request.method == "POST":
        form = ProgressUpdateForm(request.POST, project=project)
        if form.is_valid():
            update = form.save(commit=False)
            update.project = project
            update.updated_by = request.user
            update.save()

            # Keep the project's current progress in step with its latest update
            project.progress_percentage = update.progress_percentage
            if project.status == Project.STATUS_NOT_STARTED and update.progress_percentage > 0:
                project.status = Project.STATUS_ONGOING
            project.save()

            messages.success(request, f"Progress recorded at {update.progress_percentage}%.")
            if update.progress_percentage == 100 and project.status != Project.STATUS_COMPLETED:
                messages.info(request, "Progress is 100%. Edit the project to mark it Completed "
                                       "and enter the actual completion date.")
            return redirect("projects:detail", pk=project.pk)
    else:
        form = ProgressUpdateForm(project=project, initial={"progress_percentage": project.progress_percentage})

    return render(request, "projects/progress_form.html", {"form": form, "project": project})
