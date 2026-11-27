"""Helper used by list pages to split long tables into pages."""

from django.core.paginator import Paginator


def paginate(request, queryset, per_page=10):
    """
    Returns (page_obj, query_string).
    query_string keeps the current search/filter values when moving between pages.
    """
    paginator = Paginator(queryset, per_page)
    page_obj = paginator.get_page(request.GET.get("page"))

    params = request.GET.copy()
    params.pop("page", None)
    return page_obj, params.urlencode()
