from datetime import timedelta

from django.utils import timezone
from django.utils.formats import date_format, number_format
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

# The key of the orders without a point of sale, among the pks of the points
# in the recipients of the editor and the chips of the status line.
WITHOUT_POINT = "none"


def get_point_key(order):
    return str(order.point_of_sale_id) if order.point_of_sale_id else WITHOUT_POINT


def resolve_recipients(selection, orders):
    """The orders an email goes to: those of the chosen points (keys as in
    get_point_key), all with no choice."""
    selection = set(selection)
    return [
        order for order in orders if not selection or get_point_key(order) in selection
    ]


def get_preview_order(orders):
    """The first order with a customer to fill in the placeholders, or None."""
    return next((order for order in orders if order.customer_id), None)


def get_week_start(day):
    return day - timedelta(days=day.weekday())


def get_week_range(start):
    """The days of a week: "17.–23. Nov", over the end of a month
    "30. Nov – 6. Dez"."""
    end = start + timedelta(days=6)
    if start.month == end.month:
        return f"{start.day}.\u2013{date_format(end, 'j. M')}"
    return f"{date_format(start, 'j. M')} \u2013 {date_format(end, 'j. M')}"


def format_amount(value, is_money):
    amount = number_format(value, decimal_pos=0, force_grouping=True)
    return f"{amount} €" if is_money else amount


def svg_number(value):
    """A coordinate of the chart as text: the template would write a float
    with the decimal comma of the language, SVG and CSS need the point."""
    return f"{float(value):.2f}".rstrip("0").rstrip(".")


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


def get_relative_day(day, today):
    distance = (day - today).days
    if distance == 0:
        return _("today")
    if distance == 1:
        return _("tomorrow")
    return ngettext("in %(count)s day", "in %(count)s days", distance) % {
        "count": distance
    }


def get_short_day(day):
    return date_format(day, "D, d.m.")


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


def get_today():
    """Today for the head of the dashboard: the date and its ISO week."""
    today = timezone.localdate()
    return {"date": today, "week": today.isocalendar()[1]}
