from datetime import date

import pytest
from django.urls import reverse

from bakeup.shop.models import CustomerOrder
from bakeup.shop.tests.factories import (
    CustomerOrderFactory,
    CustomerOrderPositionFactory,
    PointOfSaleFactory,
    ProductionDayFactory,
)
from bakeup.users.tests.factories import UserFactory
from bakeup.workshop.tests.factories import ProductFactory

LISTS = [
    "recipe-list",
    "product-list",
    "category-list",
    "tag-list",
    "order-list",
    "customer-order-template-overview",
    "customer-list",
    "group-list",
    "point-of-sale-list",
]
HTMX = {"HTTP_HX_REQUEST": "true"}


def listed(response, attribute):
    """What the rows of the page of the table show of their records."""
    return [
        getattr(row.record, attribute)
        for row in response.context["table"].paginated_rows
    ]


@pytest.mark.parametrize("name", LISTS)
def test_anonymous_user_is_redirected_to_login_from_list(client, name):
    response = client.get(reverse(f"workshop:{name}"))

    assert response.status_code == 302
    assert response.url.startswith(reverse("account_login"))


@pytest.mark.parametrize("name", LISTS)
def test_customer_cannot_see_list(client, name):
    client.force_login(UserFactory(is_staff=False))

    response = client.get(reverse(f"workshop:{name}"))

    assert response.status_code == 403


@pytest.mark.parametrize("name", LISTS)
def test_staff_user_sees_list(client, staff_user, name):
    client.force_login(staff_user)

    response = client.get(reverse(f"workshop:{name}"))

    assert response.status_code == 200


@pytest.mark.parametrize("name", ["order-list"])
def test_list_answers_htmx_with_the_table_only(client, staff_user, name):
    client.force_login(staff_user)
    url = reverse(f"workshop:{name}")

    page = client.get(url).content.decode()
    part = client.get(url, **HTMX).content.decode()

    assert "<html" in page and 'class="list-head' in page
    assert 'id="list-region"' in page
    assert part.lstrip().startswith('<div id="list-region"')
    assert "<html" not in part and 'class="list-head' not in part


def test_list_restores_the_whole_page_from_the_history(client, staff_user):
    client.force_login(staff_user)

    response = client.get(
        reverse("workshop:order-list"),
        **HTMX,
        HTTP_HX_HISTORY_RESTORE_REQUEST="true",
    )

    assert "<html" in response.content.decode()


@pytest.fixture
def orders(tenant_db):
    """Three orders on two days at two points of sale:

    - müller: Jörg Müller, Hofladen, 3 December 2030, two Brötchen
    - o_neil: Zoë O'Neil, Hofladen, 14 January 2031
    - nguyen: Thị Nguyễn, Markt, 14 January 2031
    """
    hofladen = PointOfSaleFactory(name="Hofladen")
    markt = PointOfSaleFactory(name="Markt")
    december = ProductionDayFactory(day_of_sale=date(2030, 12, 3))
    january = ProductionDayFactory(day_of_sale=date(2031, 1, 14))
    product = ProductFactory(name="Brötchen", is_sellable=True)
    people = {
        "müller": ("Jörg", "Müller", "joerg@example.org", hofladen, december),
        "o_neil": ("Zoë", "O'Neil", "zoe@example.com", hofladen, january),
        "nguyen": ("Thị", "Nguyễn", "thi@example.org", markt, january),
    }
    orders = {}
    for key, (first, last, email, point_of_sale, day) in people.items():
        user = UserFactory(username=key, first_name=first, last_name=last, email=email)
        orders[key] = CustomerOrderFactory(
            customer=user.customer, production_day=day, point_of_sale=point_of_sale
        )
        CustomerOrderPositionFactory(order=orders[key], product=product, quantity=2)
    return orders


def order_keys(response, orders):
    keys = {order.pk: key for key, order in orders.items()}
    return [keys[pk] for pk in listed(response, "pk")]


def test_order_list_shows_all_orders_by_production_day(client, staff_user, orders):
    client.force_login(staff_user)

    response = client.get(reverse("workshop:order-list"))

    # The latest day first, of the orders of a day the one placed last.
    assert order_keys(response, orders) == ["nguyen", "o_neil", "müller"]


@pytest.mark.parametrize(
    "search, expected",
    [
        ("jörg", ["müller"]),
        ("o'neil", ["o_neil"]),
        ("NGUYỄN", ["nguyen"]),
        ("example.org", ["nguyen", "müller"]),
        ("nobody", []),
    ],
)
def test_order_list_search_matches_name_and_email(
    client, staff_user, orders, search, expected
):
    client.force_login(staff_user)

    response = client.get(reverse("workshop:order-list"), {"search": search})

    assert order_keys(response, orders) == expected


@pytest.mark.parametrize(
    "filter_name, value, expected",
    [
        ("point_of_sale", lambda o: o["müller"].point_of_sale_id, ["o_neil", "müller"]),
        (
            "production_day",
            lambda o: o["nguyen"].production_day_id,
            ["nguyen", "o_neil"],
        ),
        ("customer", lambda o: o["o_neil"].customer_id, ["o_neil"]),
        ("month", lambda o: "2030-12", ["müller"]),
    ],
)
def test_order_list_filters(client, staff_user, orders, filter_name, value, expected):
    client.force_login(staff_user)

    response = client.get(reverse("workshop:order-list"), {filter_name: value(orders)})

    assert order_keys(response, orders) == expected


def test_order_list_combines_search_and_filter_in_an_htmx_request(
    client, staff_user, orders
):
    client.force_login(staff_user)
    params = {
        "search": "example.org",
        "production_day": orders["nguyen"].production_day_id,
    }

    response = client.get(reverse("workshop:order-list"), params, **HTMX)

    assert order_keys(response, orders) == ["nguyen"]
    content = response.content.decode()
    # The toolbar is told that it is filtered and what an export downloads.
    assert '<span class="action-badge">1</span>' in content
    assert "?reset-filters" in content
    assert (
        "search=example.org&amp;production_day={}&amp;_export=csv".format(
            orders["nguyen"].production_day_id
        )
        in content
    )


def test_order_list_without_a_match_offers_to_reset_the_filters(
    client, staff_user, orders
):
    client.force_login(staff_user)

    response = client.get(reverse("workshop:order-list"), {"search": "nobody"})

    content = response.content.decode()
    assert "<table" not in content
    assert '<p class="reminder-empty-title">Nichts gefunden.</p>' in content


def test_order_list_export_keeps_the_email_column(client, staff_user, orders):
    client.force_login(staff_user)

    response = client.get(
        reverse("workshop:order-list"), {"search": "jörg", "_export": "csv"}
    )

    header, row = [line.split(",") for line in response.content.decode().splitlines()]
    assert dict(zip(header, row)) == {
        "Produktionstag": "03.12.2030",
        "Kunde": "Jörg Müller",
        "E-Mail": "joerg@example.org",
        "Abholstelle": "Hofladen",
        "Positionen": "2x Brötchen",
        "Summe": "",
        "Notiz": "",
        "Erstbestellung": "x",
        "Abgeholt": "",
    }


def picked_up(order):
    return list(order.positions.values_list("is_picked_up", flat=True))


def toggle_url(order):
    return reverse("workshop:order-is-picked-up", kwargs={"pk": order.pk})


def test_anonymous_user_cannot_mark_an_order_as_collected(client, orders):
    response = client.post(toggle_url(orders["müller"]) + "?row")

    assert response.status_code == 302
    assert picked_up(orders["müller"]) == [False]


def test_customer_cannot_mark_an_order_as_collected(client, orders):
    client.force_login(UserFactory(is_staff=False))

    response = client.post(toggle_url(orders["müller"]) + "?row")

    assert response.status_code == 302
    assert picked_up(orders["müller"]) == [False]


def test_marking_an_order_as_collected_from_the_list_returns_its_row(
    client, staff_user, orders
):
    client.force_login(staff_user)

    response = client.post(toggle_url(orders["müller"]) + "?row", **HTMX)

    assert response.status_code == 200
    assert picked_up(orders["müller"]) == [True]
    assert picked_up(orders["o_neil"]) == [False]
    row = response.content.decode()
    assert row.count("<tr") == 1 and "<table" not in row
    assert "Jörg Müller" in row and "badge-first-order" in row
    assert 'class="fas fa-check list-check"' in row
    assert "Als nicht abgeholt markieren" in row

    # A second time takes the mark back.
    response = client.post(toggle_url(orders["müller"]) + "?row", **HTMX)

    assert picked_up(orders["müller"]) == [False]
    assert "list-check" not in response.content.decode()


def test_marking_an_order_as_collected_on_its_day_returns_nothing(
    client, staff_user, orders
):
    client.force_login(staff_user)

    response = client.post(toggle_url(orders["müller"]))

    assert response.status_code == 200
    assert response.content == b""
    assert picked_up(orders["müller"]) == [True]


def test_marking_a_missing_order_as_collected_is_not_found(client, staff_user, orders):
    client.force_login(staff_user)

    response = client.post(
        reverse("workshop:order-is-picked-up", kwargs={"pk": 0}) + "?row"
    )

    assert response.status_code == 404
    assert CustomerOrder.objects.count() == 3
