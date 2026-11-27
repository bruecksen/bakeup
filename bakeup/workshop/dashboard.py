"""The dashboard: what is next, what needs the baker, how it is going.

Four blocks, each built by one function here so the view only collects them:
the next production day, the things to do, the days after it and the key
figures with the revenue per week. The figures of the days are annotated in
one query for all of them, the weekly series is one aggregation.
"""

import re
from datetime import timedelta

from django.db.models import (
    Count,
    Exists,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce, NullIf, TruncWeek
from django.utils import timezone
from django.utils.formats import date_format, number_format
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

from bakeup.shop.models import (
    Customer,
    CustomerOrder,
    CustomerOrderPosition,
    CustomerOrderTemplate,
    ProductionDay,
    ProductionDayProduct,
)
from bakeup.workshop.forms import TaskForm
from bakeup.workshop.models import (
    DismissedTodo,
    ProductionPlan,
    ReminderMessage,
    Task,
)
from bakeup.workshop.production_days import (
    get_calendar_products,
    get_day_entry_url,
    get_day_tabs,
    get_production_day_phase,
    get_production_day_url,
    is_production_day_produced,
)
from bakeup.workshop.reminders import get_notified

# The days after the next one in their block.
UPCOMING_DAYS = 6
# How far back the things to do look: a produced day whose orders nobody
# told is still worth a line a week later, older ones are history.
TODO_DAYS_BACK = 14
# A day this close without a production plan is a thing to do.
TODO_PLAN_DAYS_AHEAD = 3
TODOS_MAX = 6
# The key of a thing to do: its kind and the pk of its day or email, or of
# an own task.
TODO_KEY = re.compile(r"(mail-failed|not-notified|no-plan|no-point|task):\d+")
# A tick off is kept two months, far longer than the things to do look back.
DISMISSED_KEEP_DAYS = 60
# The products of a week in its popover, the rest are counted.
WEEK_PRODUCTS_MAX = 8
# The chart is drawn in a box of 100 × 100, the highest week reaches this
# high from the top, so its point stays clear of the edge.
CHART_TOP = 12
WEEKS = 12

# The phase of a day: its label and the colour of its dot, the colours of
# the plan states (planned, in production, produced).
PHASES = {
    "collecting": ("bg-secondary", gettext_lazy("Taking orders")),
    "handing_out": ("bg-warning", gettext_lazy("In production")),
    "produced": ("bg-success", gettext_lazy("Produced")),
}
# The tab each phase opens with get_day_entry_url, the others are the quiet
# links of the next day.
PHASE_TABS = {"collecting": "overview", "handing_out": "plan", "produced": "orders"}
STEPS = {
    "overview": ("fas fa-calendar-day", gettext_lazy("To the overview")),
    "plan": ("fas fa-clipboard-list", gettext_lazy("To the production plan")),
    "orders": ("fas fa-shopping-basket", gettext_lazy("To the orders")),
}


def _sum_per_day(queryset, day_field, field):
    """The sum of a field over the rows of each day, as a subquery."""
    return Coalesce(
        Subquery(
            queryset.order_by()
            .values(day_field)
            .annotate(total=Sum(field))
            .values("total")
        ),
        0,
        output_field=IntegerField(),
    )


def with_figures(days):
    """The figures of the days of the dashboard in one query: orders,
    pieces, revenue and the share of the published quantity sold, as the
    properties of ProductionDay count them."""
    positions = CustomerOrderPosition.objects.filter(
        order__production_day=OuterRef("pk")
    )
    days = days.annotate(
        order_count=Count("customer_orders", distinct=True),
        pieces=_sum_per_day(positions, "order__production_day_id", "quantity"),
        published=_sum_per_day(
            ProductionDayProduct.objects.filter(
                production_day=OuterRef("pk"), is_published=True
            ),
            "production_day_id",
            "max_quantity",
        ),
        sales=Subquery(
            positions.order_by()
            .values("order__production_day_id")
            .annotate(total=Sum("price_total"))
            .values("total")
        ),
        has_prices=Exists(
            ProductionDayProduct.objects.filter(
                production_day=OuterRef("pk"), product__sale_prices__isnull=False
            )
        ),
    )
    for day in days:
        day.sold = int(day.pieces / day.published * 100) if day.published else 0
        # The bar stops at full, the number says how far over it went.
        day.sold_bar = min(day.sold, 100)
        day.sales = day.sales or 0
        day.entry_url = get_day_entry_url(day)
        yield day


def get_relative_day(day, today):
    distance = (day - today).days
    if distance == 0:
        return _("today")
    if distance == 1:
        return _("tomorrow")
    return ngettext("in %(count)s day", "in %(count)s days", distance) % {
        "count": distance
    }


def get_next_day_summary(production_day):
    """The next production day as the first block: where it stands, its
    figures and the way to the tab its work is at. None without a day."""
    if production_day is None:
        return None
    (day,) = with_figures(ProductionDay.objects.filter(pk=production_day.pk))
    if is_production_day_produced(day):
        phase = "produced"
    else:
        phase = get_production_day_phase(day)
    dot, label = PHASES[phase]
    plans = day.production_plans.filter(parent_plan__isnull=True).exclude(
        state=ProductionPlan.State.CANCELED
    )
    tabs = {tab["key"]: tab for tab in get_day_tabs(day, None)}
    step = PHASE_TABS[phase]
    return {
        "day": day,
        "relative": get_relative_day(day.day_of_sale, timezone.localdate()),
        "phase": phase,
        "phase_label": label,
        "phase_css_class": dot,
        "plans": plans.count(),
        "plans_produced": plans.filter(state=ProductionPlan.State.PRODUCED).count(),
        "reminder_badge": tabs["reminder"].get("badge"),
        "step": {
            "icon": STEPS[step][0],
            "label": STEPS[step][1],
            "url": day.entry_url,
        },
        "links": [
            {"label": tab["label"], "url": tab["url"]}
            for key, tab in tabs.items()
            if key != step
        ],
    }


def get_upcoming_days(next_day):
    """The days after the next one, nearest first."""
    days = ProductionDay.objects.upcoming()
    if next_day is not None:
        days = days.exclude(pk=next_day.pk)
    days = list(with_figures(days[:UPCOMING_DAYS]))
    # The products of each day for its popover, as the calendar has them.
    products = get_calendar_products(days)
    for day in days:
        day.products = products.get(day.pk, [])
    return days


def _short_day(day):
    return date_format(day, "D, d.m.")


def get_dashboard_todos():
    """What needs the baker on the days from two weeks ago on, most urgent
    first: emails that didn't reach someone and produced days whose orders
    weren't told, then days soon without a plan, then orders without a point
    of sale. Each item is an icon, a text and the tab where it gets done.

    Each item has the key of its fact, ticked off items (DismissedTodo) stay
    away. The keys of a day's orders without email or without a point of
    sale name the day only: once ticked off, the day stays quiet even when
    an order comes or goes. A failed email is keyed by the email.
    """
    today = timezone.localdate()
    root_plans = Q(production_plans__parent_plan__isnull=True)
    days = list(
        ProductionDay.objects.filter(
            day_of_sale__gte=today - timedelta(days=TODO_DAYS_BACK)
        )
        .annotate(
            order_count=Count("customer_orders", distinct=True),
            orders_without_point=Count(
                "customer_orders",
                filter=Q(customer_orders__point_of_sale__isnull=True),
                distinct=True,
            ),
            plan_count=Count("production_plans", filter=root_plans, distinct=True),
            # Produced as is_production_day_produced has it: plans, and all
            # that weren't cancelled are produced.
            open_plans=Count(
                "production_plans",
                filter=root_plans
                & Q(
                    production_plans__state__in=[
                        ProductionPlan.State.PLANNED,
                        ProductionPlan.State.IN_PRODUCTION,
                    ]
                ),
                distinct=True,
            ),
            produced_plans=Count(
                "production_plans",
                filter=root_plans
                & Q(production_plans__state=ProductionPlan.State.PRODUCED),
                distinct=True,
            ),
        )
        .order_by("day_of_sale")
    )
    todos = []

    def add(urgency, key, day, icon, text, link, tone="primary"):
        todos.append(
            {
                "key": key,
                "sort": (urgency, abs((day.day_of_sale - today).days)),
                "icon": icon,
                "tone": tone,
                "text": text,
                "url": link,
            }
        )

    produced = [
        day
        for day in days
        if day.order_count and day.produced_plans and not day.open_plans
    ]
    orders = {}
    for order in CustomerOrder.objects.filter(production_day__in=produced).only(
        "pk", "production_day_id", "point_of_sale_id"
    ):
        orders.setdefault(order.production_day_id, []).append(order)
    for day in produced:
        day_orders = orders.get(day.pk, [])
        missing = len(day_orders) - len(get_notified(day, day_orders))
        if missing > 0:
            add(
                0,
                f"not-notified:{day.pk}",
                day,
                "fas fa-envelope",
                ngettext(
                    "%(day)s · %(count)s order without pickup email",
                    "%(day)s · %(count)s orders without pickup email",
                    missing,
                )
                % {"day": _short_day(day.day_of_sale), "count": missing},
                get_production_day_url(day, "reminder"),
            )

    failed_mails = (
        ReminderMessage.objects.filter(
            production_day__day_of_sale__gte=today - timedelta(days=TODO_DAYS_BACK)
        )
        .exclude(error_log={})
        .select_related("production_day")
        .order_by("production_day__day_of_sale", "pk")
    )
    for mail in failed_mails:
        failed = len(mail.error_log)
        add(
            0,
            f"mail-failed:{mail.pk}",
            mail.production_day,
            "fas fa-triangle-exclamation",
            ngettext(
                "%(day)s · email failed for %(count)s recipient",
                "%(day)s · email failed for %(count)s recipients",
                failed,
            )
            % {"day": _short_day(mail.production_day.day_of_sale), "count": failed},
            get_production_day_url(mail.production_day, "reminder"),
            tone="danger",
        )

    for day in days:
        distance = (day.day_of_sale - today).days
        if distance < 0:
            continue
        if distance <= TODO_PLAN_DAYS_AHEAD and not day.plan_count:
            add(
                1,
                f"no-plan:{day.pk}",
                day,
                "fas fa-clipboard-list",
                _("%(day)s · no production plan")
                % {"day": _short_day(day.day_of_sale)},
                get_production_day_url(day, "plan"),
            )
        if day.orders_without_point:
            add(
                2,
                f"no-point:{day.pk}",
                day,
                "fas fa-location-dot",
                ngettext(
                    "%(day)s · %(count)s order without point of sale",
                    "%(day)s · %(count)s orders without point of sale",
                    day.orders_without_point,
                )
                % {
                    "day": _short_day(day.day_of_sale),
                    "count": day.orders_without_point,
                },
                f"{day.get_absolute_url()}#orders",
            )
    dismissed = set(
        DismissedTodo.objects.filter(
            key__in=[todo["key"] for todo in todos]
        ).values_list("key", flat=True)
    )
    todos = [todo for todo in todos if todo["key"] not in dismissed]
    todos.sort(key=lambda todo: todo["sort"])
    return todos[:TODOS_MAX]


def get_dashboard_tasks():
    """The open tasks written on the dashboard, oldest first, each with who
    wrote it: the first name, else the username."""
    tasks = list(Task.objects.filter(done_at__isnull=True).select_related("created_by"))
    for task in tasks:
        user = task.created_by
        task.author = (user.first_name or user.username) if user else ""
        task.key = f"task:{task.pk}"
    return tasks


def get_todo_card(task_form=None, focus=False):
    """The context of the card of the things to do: the hints found in the
    data, the own tasks under them, the field to add one (with its error),
    and whether that field takes the focus, after adding one."""
    todos = get_dashboard_todos()
    tasks = get_dashboard_tasks()
    task_form = task_form or TaskForm()
    if focus:
        # Taken by project.js once htmx has swapped the card in.
        task_form.fields["text"].widget.attrs["data-focus-after-swap"] = ""
    if task_form.errors:
        task_form.fields["text"].widget.attrs["aria-describedby"] = (
            "dashboard-task-error"
        )
    return {
        "todos": todos,
        "tasks": tasks,
        "todo_count": len(todos) + len(tasks),
        "task_form": task_form,
        "focus_task": focus,
    }


def dismiss_todo(key, user):
    """Ticks a thing to do off for the whole bakery: a hint is remembered by
    its key, an own task ("task:<pk>") is done. Raises Task.DoesNotExist for
    a task that isn't open.

    What is long gone is cleaned up on the way: the hints look two weeks
    back, a tick older than DISMISSED_KEEP_DAYS can't hide anything any
    more, and tasks done that long ago are history nobody sees."""
    kind, pk = key.split(":")
    if kind == "task":
        task = Task.objects.get(pk=pk, done_at__isnull=True)
        task.done_at = timezone.now()
        task.done_by = user
        task.save(update_fields=["done_at", "done_by"])
    else:
        DismissedTodo.objects.get_or_create(key=key, defaults={"user": user})
    long_ago = timezone.now() - timedelta(days=DISMISSED_KEEP_DAYS)
    DismissedTodo.objects.filter(created__lt=long_ago).delete()
    Task.objects.filter(done_at__lt=long_ago).delete()


def get_week_start(day):
    return day - timedelta(days=day.weekday())


def format_amount(value, is_money):
    amount = number_format(value, decimal_pos=0, force_grouping=True)
    return f"{amount} €" if is_money else amount


def svg_number(value):
    """A coordinate of the chart as text: the template would write a float
    with the decimal comma of the language, SVG and CSS need the point."""
    return f"{float(value):.2f}".rstrip("0").rstrip(".")


def get_week_range(start):
    """The days of a week: "17.–23. Nov", over the end of a month
    "30. Nov – 6. Dez"."""
    end = start + timedelta(days=6)
    if start.month == end.month:
        return f"{start.day}.\u2013{date_format(end, 'j. M')}"
    return f"{date_format(start, 'j. M')} \u2013 {date_format(end, 'j. M')}"


def get_week_products(first_week, end):
    """The products sold per week, most first, in one aggregation."""
    products = {}
    for row in (
        CustomerOrderPosition.objects.filter(
            order__production_day__day_of_sale__gte=first_week,
            order__production_day__day_of_sale__lt=end,
        )
        .annotate(
            week=TruncWeek("order__production_day__day_of_sale"),
            name=Coalesce(NullIf("product__display_name", Value("")), "product__name"),
        )
        .values("week", "name")
        .annotate(quantity=Sum("quantity"))
        .order_by("week", "-quantity", "name")
    ):
        products.setdefault(row["week"], []).append(
            {"name": row["name"], "quantity": row["quantity"]}
        )
    return products


def get_weekly_revenue(weeks=WEEKS):
    """The revenue per week of sale of the last weeks up to this one, with
    the weeks without orders. A tenant without prices gets the pieces.

    The chart has a bar per week for its orders, scaled to the week with
    the most, and the line of the revenue (the pieces without prices) with a
    point per week on its own scale. Each week has its value, its point (x
    and y in percent of the box, y from the top), the height of its bar,
    its label for screen readers ("KW 47 · 480 €") and what its popover
    shows: the days of the week, the orders and the products sold. The line
    and the area under it are SVG paths through the points.
    """
    this_week = get_week_start(timezone.localdate())
    first_week = this_week - timedelta(weeks=weeks - 1)
    end = this_week + timedelta(weeks=1)
    rows = {
        row["week"]: row
        for row in CustomerOrderPosition.objects.filter(
            order__production_day__day_of_sale__gte=first_week,
            order__production_day__day_of_sale__lt=end,
        )
        .annotate(week=TruncWeek("order__production_day__day_of_sale"))
        .values("week")
        .annotate(
            revenue=Sum("price_total"),
            pieces=Sum("quantity"),
            orders=Count("order", distinct=True),
        )
        .order_by("week")
    }
    products = get_week_products(first_week, end)
    is_money = any(row["revenue"] for row in rows.values())
    series = []
    for index in range(weeks):
        start = first_week + timedelta(weeks=index)
        row = rows.get(start, {})
        value = (row.get("revenue") if is_money else row.get("pieces")) or 0
        week = start.isocalendar()[1]
        sold = products.get(start, [])
        series.append(
            {
                "start": start,
                "week": week,
                "range": get_week_range(start),
                "value": value,
                "amount": format_amount(value, is_money),
                "orders": row.get("orders", 0),
                "products": sold[:WEEK_PRODUCTS_MAX],
                "more_products": max(0, len(sold) - WEEK_PRODUCTS_MAX),
                "is_current": start == this_week,
                "label": _("CW %(week)s · %(value)s")
                % {"week": week, "value": format_amount(value, is_money)},
            }
        )
    highest = max(week["value"] for week in series)
    most_orders = max(week["orders"] for week in series)
    reach = 100 - CHART_TOP

    def y(value):
        return 100 - (value / highest * reach if highest else 0)

    for index, week in enumerate(series):
        week["x"] = svg_number((index + 0.5) * 100 / weeks)
        week["y"] = svg_number(y(week["value"]))
        week["bar"] = svg_number(
            week["orders"] / most_orders * reach if most_orders else 0
        )
    line = " L ".join(f"{week['x']} {week['y']}" for week in series)
    return {
        "weeks": series,
        "is_money": is_money,
        "line": f"M {line}",
        "area": f"M {series[0]['x']} 100 L {line} L {series[-1]['x']} 100 Z",
        # The half and the top of the scale, unlabelled: bars and line have a
        # scale each, the values are in the popovers.
        "grid": [svg_number(CHART_TOP + reach / 2), svg_number(CHART_TOP)],
    }


def get_change(current, previous, is_percent=False):
    """The change from last week for its chip: "12 %" or "4" with the
    direction for the arrow and the colour, in percent of last week's value
    for the revenue (none without one), the difference for the orders."""
    difference = current - previous
    direction = "up" if difference > 0 else "down" if difference < 0 else "same"
    if is_percent:
        if not previous:
            return None
        amount = f"{number_format(abs(round(difference * 100 / previous)))}\u00a0%"
    else:
        amount = number_format(abs(difference))
    return {"direction": direction, "amount": amount}


def get_key_figures(weekly):
    """This week against the last one, from the weekly series, and the
    subscriptions and new customers."""
    this_week, last_week = weekly["weeks"][-1], weekly["weeks"][-2]
    return {
        "is_money": weekly["is_money"],
        "value": format_amount(this_week["value"], weekly["is_money"]),
        "value_change": get_change(
            this_week["value"], last_week["value"], is_percent=True
        ),
        "orders": this_week["orders"],
        "orders_change": get_change(this_week["orders"], last_week["orders"]),
        "subscriptions": CustomerOrderTemplate.objects.active().count(),
        "new_customers": Customer.objects.filter(
            created__gte=timezone.now() - timedelta(days=30)
        ).count(),
    }


def get_greeting(user):
    """The title of the dashboard: a greeting by the time of day with the
    first name, the full name or the username of who is logged in."""
    hour = timezone.localtime().hour
    if hour < 11:
        greeting = _("Good morning, %(name)s")
    elif hour < 18:
        greeting = _("Hello, %(name)s")
    else:
        greeting = _("Good evening, %(name)s")
    return greeting % {"name": user.first_name or user}


def get_status_line(next_day, todo_count):
    """One sentence under the greeting where the bakery stands: the next
    production day with its orders, then how many things there are to do
    (hints and own tasks, as the card counts them), left out when none.
    next_day is the summary of get_next_day_summary, or None."""
    if next_day is None:
        parts = [_("No production day planned")]
    else:
        day = next_day["day"]
        if day.day_of_sale == timezone.localdate():
            parts = [_("Today is a production day")]
        else:
            parts = [
                _("Next production day %(when)s (%(date)s)")
                % {"when": next_day["relative"], "date": _short_date(day.day_of_sale)}
            ]
        parts.append(
            ngettext("%(count)s order", "%(count)s orders", day.order_count)
            % {"count": day.order_count}
        )
    if todo_count:
        parts.append(
            ngettext("%(count)s thing to do", "%(count)s things to do", todo_count)
            % {"count": todo_count}
        )
    return " · ".join(parts)


def _short_date(day):
    return date_format(day, "D, j. M")


def get_today():
    """Today for the head of the dashboard: the date and its ISO week."""
    today = timezone.localdate()
    return {"date": today, "week": today.isocalendar()[1]}
