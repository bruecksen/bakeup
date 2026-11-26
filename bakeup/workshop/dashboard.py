"""The dashboard: what is next, what needs the baker, how it is going.

Four blocks, each built by one function here so the view only collects them:
the next production day, the things to do, the days after it and the key
figures with the revenue per week. The figures of the days are annotated in
one query for all of them, the weekly series is one aggregation.
"""

from datetime import timedelta

from django.db.models import (
    Count,
    Exists,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Sum,
)
from django.db.models.functions import Coalesce, TruncWeek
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
from bakeup.workshop.models import ProductionPlan, ReminderMessage
from bakeup.workshop.production_days import (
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
    return list(with_figures(days[:UPCOMING_DAYS]))


def _short_day(day):
    return date_format(day, "D, d.m.")


def get_dashboard_todos():
    """What needs the baker on the days from two weeks ago on, most urgent
    first: emails that didn't reach someone and produced days whose orders
    weren't told, then days soon without a plan, then orders without a point
    of sale. Each item is an icon, a text and the tab where it gets done."""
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

    def add(urgency, day, icon, text, link, tone="primary"):
        todos.append(
            {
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
                day,
                "fas fa-envelope",
                ngettext(
                    "%(day)s is produced, %(count)s order has no pickup email yet",
                    "%(day)s is produced, %(count)s orders have no pickup email yet",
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
            mail.production_day,
            "fas fa-triangle-exclamation",
            ngettext(
                "A pickup email of %(day)s didn't reach %(count)s recipient",
                "A pickup email of %(day)s didn't reach %(count)s recipients",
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
                day,
                "fas fa-clipboard-list",
                _("%(day)s has no production plan yet")
                % {"day": _short_day(day.day_of_sale)},
                get_production_day_url(day, "plan"),
            )
        if day.orders_without_point:
            add(
                2,
                day,
                "fas fa-location-dot",
                ngettext(
                    "%(count)s order of %(day)s has no point of sale",
                    "%(count)s orders of %(day)s have no point of sale",
                    day.orders_without_point,
                )
                % {
                    "day": _short_day(day.day_of_sale),
                    "count": day.orders_without_point,
                },
                f"{day.get_absolute_url()}#orders",
            )
    todos.sort(key=lambda todo: todo["sort"])
    return todos[:TODOS_MAX]


def get_week_start(day):
    return day - timedelta(days=day.weekday())


def format_amount(value, is_money):
    amount = number_format(value, decimal_pos=0, force_grouping=True)
    return f"{amount} €" if is_money else amount


def get_weekly_revenue(weeks=WEEKS):
    """The revenue per week of sale of the last weeks up to this one, with
    the weeks without orders. A tenant without prices gets the pieces.

    Each week has its value, the height of its bar against the highest week
    and its label for the title and screen readers ("KW 47 · 480 €")."""
    this_week = get_week_start(timezone.localdate())
    first_week = this_week - timedelta(weeks=weeks - 1)
    rows = {
        row["week"]: row
        for row in CustomerOrderPosition.objects.filter(
            order__production_day__day_of_sale__gte=first_week,
            order__production_day__day_of_sale__lt=this_week + timedelta(weeks=1),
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
    is_money = any(row["revenue"] for row in rows.values())
    series = []
    for index in range(weeks):
        start = first_week + timedelta(weeks=index)
        row = rows.get(start, {})
        value = (row.get("revenue") if is_money else row.get("pieces")) or 0
        week = start.isocalendar()[1]
        series.append(
            {
                "start": start,
                "week": week,
                "value": value,
                "amount": number_format(value, decimal_pos=0, force_grouping=True),
                "orders": row.get("orders", 0),
                "is_current": start == this_week,
                "label": _("CW %(week)s · %(value)s")
                % {"week": week, "value": format_amount(value, is_money)},
            }
        )
    highest = max(week["value"] for week in series)
    for week in series:
        week["height"] = round(week["value"] * 100 / highest) if highest else 0
    return {"weeks": series, "is_money": is_money}


def get_change(current, previous, is_percent=False):
    """The change from last week as "+12 %" or "−4": in percent of last
    week's value for the revenue, none without one, the difference for the
    orders. The direction is for the colour."""
    difference = current - previous
    direction = "up" if difference > 0 else "down" if difference < 0 else ""
    if is_percent:
        if not previous:
            return None
        amount = f"{number_format(abs(round(difference * 100 / previous)))}\u00a0%"
    else:
        amount = number_format(abs(difference))
    sign = {"up": "+", "down": "\u2212", "": "\u00b1"}[direction]
    return {
        "direction": direction,
        "label": _("%(change)s vs. last week") % {"change": f"{sign}{amount}"},
    }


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
