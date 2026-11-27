"""Where a production day stands and where its pages are: the helpers the
day pages and the dashboard share. They live apart from views.py so the
dashboard can use them without importing the views, which import it."""

from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from bakeup.shop.models import CustomerOrderPosition, ProductionDayProduct
from bakeup.workshop.models import ProductionPlan
from bakeup.workshop.reminders import get_reminder_badge


def get_day_entry_url(production_day):
    """Where the sidebar entry of the production days opens a day: on the tab
    its work is at. The overview while orders come in, the plan once a plan
    is started, the orders to hand out once everything is produced."""
    day_url = reverse(
        "workshop:production-day-detail", kwargs={"pk": production_day.pk}
    )
    if is_production_day_produced(production_day):
        return f"{day_url}#orders"
    if get_production_day_phase(production_day) == "handing_out":
        return reverse(
            "workshop:production-plan-production-day", kwargs={"pk": production_day.pk}
        )
    return day_url


# Where a day of the calendar or the day switcher leads: the URL name, its
# argument for the day, and the part of that page htmx swaps. The pickup
# emails have an editor that doesn't survive a swap, they load the page.
CALENDAR_LINKS = {
    "day": ("workshop:production-day-detail", "pk", "#production-day-detail"),
    "plan": ("workshop:production-plan-production-day", "pk", "#production-day"),
    "reminder": ("workshop:production-day-reminder", "production_day", None),
}


def get_production_day_url(production_day, link):
    url_name, kwarg, _target = CALENDAR_LINKS[link]
    return reverse(url_name, kwargs={kwarg: production_day.pk})


def get_day_tabs(production_day, active):
    """The sections of a production day, the tab row of its pages.

    Overview and orders are panes of the day page, there they switch without
    loading. The ingredients are a view of the plan, the delivery bill is
    printed from the orders. From the plan and the pickup
    emails they link to the day page, the hash opens the pane.

    Between the day page and the plan htmx swaps the page (swap_url), a full
    load felt slow. The pickup emails load: their editor needs the scripts of
    its page and doesn't survive a swap.

    The orders carry their number, the pickup emails how far they got once
    one is sent. The products are counted in the last row of their table on
    the overview.
    """
    on_day = active == "day"
    day_url = production_day.get_absolute_url()
    # Every order with its point of sale: their number is the badge of the
    # orders, and they tell how far the pickup emails got.
    order_points = list(
        production_day.customer_orders.values_list("pk", "point_of_sale_id")
    )
    tabs = [
        {"key": "overview", "label": _("Overview"), "is_active": on_day},
        {
            "key": "orders",
            "label": _("Orders"),
            "badge": len(order_points),
        },
    ]
    for tab in tabs:
        tab.update(is_pane=on_day, url=f"{day_url}#{tab['key']}")
        if active == "plan":
            tab["swap_url"] = day_url
    for link, label in [
        ("plan", _("Production plan")),
        ("reminder", _("Pickup emails")),
    ]:
        tabs.append(
            {
                "key": link,
                "label": label,
                "url": get_production_day_url(production_day, link),
                "is_active": active == link,
            }
        )
        if link == "reminder":
            badge = get_reminder_badge(production_day, order_points)
            if badge:
                tabs[-1]["badge"] = badge
        if link == "plan":
            if on_day:
                tabs[-1]["swap_url"] = tabs[-1]["url"]
            if is_production_day_produced(production_day):
                tabs[-1]["badge"] = "✓"
    return tabs


def is_production_day_produced(production_day):
    """The day is baked: it has plans and every one that wasn't cancelled is
    produced. The check of the plan tab, like the one of the pickup emails
    when everybody is told."""
    states = set(
        production_day.production_plans.filter(parent_plan__isnull=True)
        .exclude(state=ProductionPlan.State.CANCELED)
        .values_list("state", flat=True)
    )
    return states == {ProductionPlan.State.PRODUCED}


def get_production_day_phase(production_day):
    """Where the day stands, from the state of its plans.

    "collecting" until a plan is started: the orders are edited. "handing
    out" once any plan is in production or produced, also when others are
    still planned: the orders are packed and picked up. Cancelled plans
    don't count.
    """
    started = production_day.production_plans.filter(
        parent_plan__isnull=True,
        state__in=[ProductionPlan.State.IN_PRODUCTION, ProductionPlan.State.PRODUCED],
    ).exists()
    return "handing_out" if started else "collecting"


def get_calendar_products(production_days):
    """The products of each day with ordered and maximum quantity.

    A position is of the product itself or of its copy in the plan, like in
    ProductionDayProduct.get_order_quantity.
    """
    ordered = {
        (day, product): quantity
        for day, product, quantity in CustomerOrderPosition.objects.filter(
            order__production_day__in=production_days
        )
        .annotate(day_product=Coalesce("product__product_template", "product"))
        .values_list("order__production_day", "day_product")
        .annotate(quantity=Sum("quantity"))
    }
    products = {}
    for day_product in (
        ProductionDayProduct.objects.filter(production_day__in=production_days)
        .select_related("product")
        .order_by("product__name")
    ):
        key = (day_product.production_day_id, day_product.product_id)
        products.setdefault(day_product.production_day_id, []).append(
            {
                "name": day_product.product.name,
                "ordered": ordered.get(key, 0),
                "max": day_product.max_quantity,
            }
        )
    return products
