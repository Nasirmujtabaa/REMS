import datetime

from django.core.paginator import Paginator
from django.db.models import Count
from django.db.models.functions import TruncMonth


def last_months(n):
    today = datetime.date.today().replace(day=1)
    y, m, out = today.year, today.month, []
    for _ in range(n):
        out.append((y, m))
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    return list(reversed(out))


def monthly_series(qs, field="created_at", n=6):
    """Counts per month for the last n months -> (labels, values) for Chart.js."""
    months = last_months(n)
    first = datetime.date(months[0][0], months[0][1], 1)
    rows = qs.filter(**{f"{field}__date__gte": first}).annotate(m=TruncMonth(field)).values("m").annotate(c=Count("id"))
    lookup = {(r["m"].year, r["m"].month): r["c"] for r in rows}
    labels = [datetime.date(y, m, 1).strftime("%b %Y") for y, m in months]
    return labels, [lookup.get(k, 0) for k in months]


def apply_sort(request, qs, allowed, default):
    """?sort=field&dir=asc|desc, limited to a whitelist of fields."""
    field = request.GET.get("sort", default)
    if field not in allowed:
        field = default
    direction = "" if request.GET.get("dir") == "asc" else "-"
    return qs.order_by(f"{direction}{allowed[field]}", "-id"), field, "asc" if direction == "" else "desc"


def paginate(request, qs, per_page=10):
    page = Paginator(qs, per_page).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return page, params.urlencode()
