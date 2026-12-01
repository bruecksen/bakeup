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
