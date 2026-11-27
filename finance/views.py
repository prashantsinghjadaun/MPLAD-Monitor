"""Views for recording and viewing project expenditure."""

import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from mplad_monitor.utils import paginate
from projects.models import Project
from projects.templatetags.mplad_extras import inr

from .forms import ExpenditureFilterForm, ExpenditureForm
from .models import Expenditure


def warn_if_over_budget(request, project):
    """Show a warning (not an error) when spending goes past the allocated budget."""
    if project.total_expenditure() > project.allocated_budget:
        messages.warning(
            request,
            f"Total spending on “{project.name}” is now {project.utilization_percentage()}% "
            f"of its allocated budget. Run anomaly detection to flag it for review.",
        )


def _filtered_expenditures(request):
    expenditures = Expenditure.objects.select_related("project", "recorded_by")
    filter_form = ExpenditureFilterForm(request.GET or None)
    if filter_form.is_valid():
        q = filter_form.cleaned_data.get("q")
        project = filter_form.cleaned_data.get("project")
        category = filter_form.cleaned_data.get("category")
        if q:
            expenditures = expenditures.filter(Q(vendor_name__icontains=q) | Q(bill_number__icontains=q))
        if project:
            expenditures = expenditures.filter(project=project)
        if category:
            expenditures = expenditures.filter(category=category)
    return expenditures, filter_form


@login_required
@permission_required("finance.view_expenditure", raise_exception=True)
def expenditure_list(request):
    expenditures, filter_form = _filtered_expenditures(request)

    # aggregate() returns one total for the whole (filtered) list
    filtered_total = expenditures.aggregate(total=Sum("amount"))["total"] or 0

    page_obj, query_string = paginate(request, expenditures, per_page=15)
    context = {
        "filter_form": filter_form,
        "page_obj": page_obj,
        "query_string": query_string,
        "filtered_total": filtered_total,
        "result_count": expenditures.count(),
    }
    return render(request, "finance/expenditure_list.html", context)


@login_required
@permission_required("finance.view_expenditure", raise_exception=True)
def expenditure_export_csv(request):
    expenditures, _ = _filtered_expenditures(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="expenditures.csv"'

    writer = csv.writer(response)
    writer.writerow(["ID", "Date", "Project", "Vendor", "Bill Number", "Category", "Amount", "Recorded By", "Has Attachment"])
    for item in expenditures:
        writer.writerow([
            item.pk,
            item.expenditure_date.strftime("%Y-%m-%d"),
            item.project.name,
            item.vendor_name,
            item.bill_number,
            item.get_category_display(),
            str(item.amount),
            item.recorded_by.username if item.recorded_by else "",
            "Yes" if item.bill_attachment else "No",
        ])
    return response


@login_required
@permission_required("finance.add_expenditure", raise_exception=True)
def expenditure_create(request):
    if request.method == "POST":
        form = ExpenditureForm(request.POST, request.FILES)
        if form.is_valid():
            expenditure = form.save(commit=False)
            expenditure.recorded_by = request.user
            expenditure.save()
            messages.success(request, f"Expenditure of {inr(expenditure.amount)} was recorded.")
            warn_if_over_budget(request, expenditure.project)
            return redirect("projects:detail", pk=expenditure.project.pk)
    else:
        # When opened from a project page (?project=5) pre-select that project
        initial = {}
        project_id = request.GET.get("project")
        if project_id and project_id.isdigit() and Project.objects.filter(pk=project_id).exists():
            initial["project"] = project_id
        form = ExpenditureForm(initial=initial)

    return render(request, "finance/expenditure_form.html", {"form": form, "is_edit": False})


@login_required
@permission_required("finance.change_expenditure", raise_exception=True)
def expenditure_update(request, pk):
    expenditure = get_object_or_404(Expenditure, pk=pk)
    if request.method == "POST":
        form = ExpenditureForm(request.POST, request.FILES, instance=expenditure)
        if form.is_valid():
            form.save()
            messages.success(request, "Expenditure was updated.")
            warn_if_over_budget(request, expenditure.project)
            return redirect("projects:detail", pk=expenditure.project.pk)
    else:
        form = ExpenditureForm(instance=expenditure)
    return render(request, "finance/expenditure_form.html",
                  {"form": form, "is_edit": True, "expenditure": expenditure})


@login_required
@permission_required("finance.delete_expenditure", raise_exception=True)
def expenditure_delete(request, pk):
    expenditure = get_object_or_404(Expenditure, pk=pk)
    if request.method == "POST":
        project_pk = expenditure.project.pk
        expenditure.delete()
        messages.success(request, "Expenditure was deleted.")
        return redirect("projects:detail", pk=project_pk)
    return render(request, "finance/expenditure_confirm_delete.html", {"expenditure": expenditure})
