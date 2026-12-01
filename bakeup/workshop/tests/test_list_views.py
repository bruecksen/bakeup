import json
from datetime import UTC, date, datetime

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import Group
from django.urls import reverse
from djmoney.money import Money
from taggit.models import Tag

from bakeup.shop.models import CustomerOrder, PointOfSale, ProductionDay
from bakeup.shop.tests.factories import (
    CustomerOrderFactory,
    CustomerOrderPositionFactory,
    CustomerOrderTemplateFactory,
    CustomerOrderTemplatePositionFactory,
    PointOfSaleFactory,
    ProductionDayFactory,
)
from bakeup.users.tests.factories import UserFactory
from bakeup.workshop.models import Category, Product, ProductPrice
from bakeup.workshop.tests.factories import ProductFactory, add, create_categories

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


@pytest.mark.parametrize("name", LISTS)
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


def test_order_list_opens_with_the_filters_it_was_left_with(client, staff_user, orders):
    client.force_login(staff_user)
    url = reverse("workshop:order-list")
    client.get(url, {"search": "example.org"})

    response = client.get(url)

    assert response.status_code == 302
    assert response["Location"] == url + "?search=example.org"


def test_going_back_to_the_unfiltered_order_list_shows_it_unfiltered(
    client, staff_user, orders
):
    client.force_login(staff_user)
    url = reverse("workshop:order-list")
    everything = order_keys(client.get(url), orders)
    client.get(url, {"search": "example.org"}, **HTMX)

    # The browser's back button makes htmx ask for the address it left.
    response = client.get(url, **HTMX, HTTP_HX_HISTORY_RESTORE_REQUEST="true")

    assert response.status_code == 200
    assert order_keys(response, orders) == everything
    assert "<html" in response.content.decode(), "going back needs the whole page"
    # The filters are forgotten, so a reload shows the same list.
    assert client.get(url).status_code == 200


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


def names(response, attribute="name"):
    return listed(response, attribute)


@pytest.fixture
def products(tenant_db):
    """Two products of the range and two ingredients:

    - Brötchen (sold, abo product, in Bread, tagged "vegan")
    - Käsestange (sold, in Bread, described as "mit Bergkäse")
    - Roggenmehl (ingredient, in Ingredients > Flour > Rye, tagged "vegan")
    - Salz (ingredient, no category)
    """
    categories = create_categories()
    products = {
        "Brötchen": ProductFactory(
            name="Brötchen",
            category=categories["bread"],
            is_sellable=True,
            is_recurring=True,
        ),
        "Käsestange": ProductFactory(
            name="Käsestange",
            description="mit Bergkäse",
            category=categories["bread"],
            is_sellable=True,
        ),
        "Roggenmehl": ProductFactory(name="Roggenmehl", category=categories["rye"]),
        "Salz": ProductFactory(name="Salz"),
    }
    products["Brötchen"].tags.add("vegan")
    products["Roggenmehl"].tags.add("vegan")
    return products


@pytest.mark.parametrize(
    "name, params, expected",
    [
        ("recipe-list", {}, ["Brötchen", "Käsestange"]),
        ("product-list", {}, ["Roggenmehl", "Salz"]),
        (
            "product-list",
            {"all": "1"},
            ["Brötchen", "Käsestange", "Roggenmehl", "Salz"],
        ),
        ("recipe-list", {"search": "KÄSE"}, ["Käsestange"]),
        ("recipe-list", {"search": "bergkäse"}, ["Käsestange"]),
        ("product-list", {"search": "käse"}, []),
    ],
)
def test_product_lists_show_and_search_their_products(
    client, staff_user, products, name, params, expected
):
    client.force_login(staff_user)

    response = client.get(reverse(f"workshop:{name}"), {"sort": "name", **params})

    assert names(response) == expected


@pytest.mark.parametrize(
    "name, category, expected",
    [
        # A category lists the products of its descendants.
        ("product-list", "Ingredients", ["Roggenmehl"]),
        ("product-list", "Flour", ["Roggenmehl"]),
        ("product-list", "Wheat", []),
        ("recipe-list", "Bread", ["Brötchen", "Käsestange"]),
    ],
)
def test_product_lists_filter_by_category(
    client, staff_user, products, name, category, expected
):
    client.force_login(staff_user)
    params = {"category": Category.objects.get(name=category).pk, "sort": "name"}

    response = client.get(reverse(f"workshop:{name}"), params)

    assert names(response) == expected


def test_product_list_filters_all_products_by_tag(client, staff_user, products):
    client.force_login(staff_user)
    params = {"all": "1", "tag": Tag.objects.get(name="vegan").pk, "sort": "name"}

    response = client.get(reverse("workshop:product-list"), params)

    assert names(response) == ["Brötchen", "Roggenmehl"]
    # The toolbar keeps listing all products while it filters.
    assert '<input type="hidden" name="all" value="1">' in response.content.decode()


def test_product_range_marks_abo_products(client, staff_user, products):
    client.force_login(staff_user)

    response = client.get(reverse("workshop:recipe-list"))

    content = response.content.decode()
    assert content.count('<span class="list-chip">Abo</span>') == 1


def test_category_list_is_the_tree_with_the_products_of_each_branch(
    client, staff_user, products
):
    client.force_login(staff_user)

    response = client.get(reverse("workshop:category-list"))

    assert [
        (row.record.depth, row.record.name, row.record.get_product_count())
        for row in response.context["table"].paginated_rows
    ] == [
        (1, "Bread", 2),
        (1, "Dough", 0),
        (2, "Main dough", 0),
        (2, "Pre dough", 0),
        (1, "Ingredients", 1),
        (2, "Flour", 1),
        (3, "Rye", 1),
        (3, "Wheat", 0),
        (2, "Liquids", 0),
        (2, "Salt", 0),
        (2, "Starter", 0),
        # Created with the tenant.
        (1, "META PRODUCTS", 0),
    ]


def test_category_list_search_finds_categories_of_every_level(
    client, staff_user, products
):
    client.force_login(staff_user)

    response = client.get(reverse("workshop:category-list"), {"search": "dough"})

    assert names(response) == ["Dough", "Main dough", "Pre dough"]


def test_tag_list_counts_and_searches_tags(client, staff_user, products):
    products["Salz"].tags.add("Bio")
    client.force_login(staff_user)
    url = reverse("workshop:tag-list")

    response = client.get(url)

    assert [
        (row.record.name, row.record.num_times)
        for row in response.context["table"].paginated_rows
    ] == [("Bio", 1), ("vegan", 2)]
    assert names(client.get(url, {"search": "VEG"})) == ["vegan"]


@pytest.fixture
def customers(tenant_db, products):
    """Three customers:

    - Jörg Müller, joerg@example.org, Hofladen, in the group Stammkunden,
      with a running abo of Brötchen
    - Zoë O'Neil, zoe@example.com, Markt
    - Thị Nguyễn, thi@example.org, no point of sale, inactive
    """
    hofladen = PointOfSaleFactory(name="Hofladen", short_name="Hof", city="Leipzig")
    markt = PointOfSaleFactory(name="Markt", is_primary=True)
    regulars = Group.objects.create(name="Stammkunden")
    Group.objects.create(name="Mitarbeiter")
    people = {
        "müller": ("Jörg", "Müller", "joerg@example.org", hofladen, True),
        "o_neil": ("Zoë", "O'Neil", "zoe@example.com", markt, True),
        "nguyen": ("Thị", "Nguyễn", "thi@example.org", None, False),
    }
    customers = {}
    for key, (first, last, email, point_of_sale, is_active) in people.items():
        user = UserFactory(
            username=key,
            first_name=first,
            last_name=last,
            email=email,
            is_active=is_active,
        )
        customers[key] = user.customer
        customers[key].point_of_sale = point_of_sale
        customers[key].save()
    customers["müller"].user.groups.add(regulars)
    abo = CustomerOrderTemplateFactory(customer=customers["müller"])
    CustomerOrderTemplatePositionFactory(
        order_template=abo, product=products["Brötchen"], quantity=3
    )
    return customers


def customer_keys(response):
    return [
        row.record.user.username for row in response.context["table"].paginated_rows
    ]


@pytest.mark.parametrize(
    "params, expected",
    [
        (lambda c: {}, ["müller", "nguyen", "o_neil"]),
        (lambda c: {"search": "o'neil"}, ["o_neil"]),
        (lambda c: {"search": "example.org"}, ["müller", "nguyen"]),
        (lambda c: {"point_of_sale": c["o_neil"].point_of_sale_id}, ["o_neil"]),
        (lambda c: {"group": Group.objects.get(name="Stammkunden").pk}, ["müller"]),
        (lambda c: {"group": Group.objects.get(name="Mitarbeiter").pk}, []),
        (
            lambda c: {"abo_product": Product.objects.get(name="Brötchen").pk},
            ["müller"],
        ),
        (
            lambda c: {
                "search": "example.org",
                "point_of_sale": c["müller"].point_of_sale_id,
            },
            ["müller"],
        ),
    ],
)
def test_customer_list_search_and_filters(
    client, staff_user, customers, params, expected
):
    client.force_login(staff_user)

    response = client.get(
        reverse("workshop:customer-list"), {"sort": "name", **params(customers)}
    )

    # The staff user is no customer of the fixture and has no name to match.
    assert [key for key in customer_keys(response) if key != "baker"] == expected


def test_customer_list_shows_name_email_and_inactive_customers(
    client, staff_user, customers
):
    client.force_login(staff_user)

    response = client.get(reverse("workshop:customer-list"), {"search": "nguy"})

    cells = BeautifulSoup(response.content, "html.parser").select("tbody tr td")
    detail_url = reverse(
        "workshop:customer-detail", kwargs={"pk": customers["nguyen"].pk}
    )
    assert cells[0].a["href"] == detail_url
    assert cells[0].get_text(" ", strip=True) == "Thị Nguyễn thi@example.org"
    assert [chip.get_text() for chip in cells[3].select(".list-chip")] == ["Inaktiv"]


def test_customer_export_keeps_its_columns(client, staff_user, customers):
    client.force_login(staff_user)
    customers["müller"].street = "Große Gasse"
    customers["müller"].street_number = "12a"
    customers["müller"].save()

    user = customers["müller"].user
    user.date_joined = datetime(2024, 3, 5, 10, 30, tzinfo=UTC)
    user.save()

    response = client.get(
        reverse("workshop:customer-list"), {"search": "jörg", "_export": "csv"}
    )

    header, row = [line.split(",") for line in response.content.decode().splitlines()]
    number = str(customers["müller"].customer_number)
    assert dict(zip(header, row)) == {
        "#": number,
        "E-Mail": "joerg@example.org",
        "Vorname": "Jörg",
        "Nachname": "Müller",
        "Mitglied seit": "2024-03-05 10:30:00+00:00",
        "Erstbestellung": "—",
        "Aktiv": "True",
        "Abholstelle": "Hof",
        "Straße": "Große Gasse 12a",
        "PLZ": "",
        "Stadt": "",
        "Telefonnummer": "",
    }


@pytest.mark.parametrize(
    "search, expected",
    [
        # Editors and Moderators are created with the tenant.
        ("", ["Editors", "Mitarbeiter", "Moderators", "Stammkunden"]),
        ("STAMM", ["Stammkunden"]),
        ("xyz", []),
    ],
)
def test_group_list_search(client, staff_user, customers, search, expected):
    client.force_login(staff_user)

    response = client.get(
        reverse("workshop:group-list"), {"search": search, "sort": "name"}
    )

    assert names(response) == expected


@pytest.mark.parametrize(
    "search, expected",
    [
        ("", ["Hofladen", "Markt"]),
        ("hofl", ["Hofladen"]),
        ("HOF", ["Hofladen"]),
        ("leipzig", ["Hofladen"]),
        ("kiosk", []),
    ],
)
def test_point_of_sale_list_search_matches_name_short_name_and_city(
    client, staff_user, customers, search, expected
):
    client.force_login(staff_user)

    response = client.get(
        reverse("workshop:point-of-sale-list"), {"search": search, "sort": "name"}
    )

    assert names(response) == expected


def test_point_of_sale_list_marks_the_primary_and_counts_customers(
    client, staff_user, customers
):
    client.force_login(staff_user)

    response = client.get(reverse("workshop:point-of-sale-list"), {"search": "markt"})

    cells = BeautifulSoup(response.content, "html.parser").select("tbody tr td")
    assert cells[0].get_text(" ", strip=True) == "Markt Primär"
    assert cells[3].get_text(strip=True) == "1"


def test_subscription_list_shows_abo_products_with_their_subscriptions(
    client, staff_user, customers
):
    client.force_login(staff_user)
    url = reverse("workshop:customer-order-template-overview")

    response = client.get(url)

    # Käsestange is sold but can't be subscribed to.
    assert [
        (row.record.name, row.record.abo_count, row.record.abo_sum)
        for row in response.context["table"].paginated_rows
    ] == [("Brötchen", 1, 3)]
    assert names(client.get(url, {"search": "bröt"})) == ["Brötchen"]
    assert names(client.get(url, {"search": "käse"})) == []


@pytest.mark.parametrize(
    "name, record, entry",
    [
        ("recipe-list", lambda: Product.objects.get(name="Brötchen"), "product-detail"),
        ("product-list", lambda: Product.objects.get(name="Salz"), "product-detail"),
        ("category-list", lambda: Category.objects.get(name="Rye"), "category-update"),
        ("tag-list", lambda: Tag.objects.get(name="vegan"), "tag-update"),
        (
            "customer-order-template-overview",
            lambda: Product.objects.get(name="Brötchen"),
            "product-detail",
        ),
        ("group-list", lambda: Group.objects.get(name="Stammkunden"), "group-detail"),
        (
            "point-of-sale-list",
            lambda: PointOfSale.objects.get(name="Hofladen"),
            "point-of-sale-detail",
        ),
    ],
)
def test_first_column_of_a_list_leads_to_its_entry(
    client, staff_user, customers, name, record, entry
):
    client.force_login(staff_user)
    record = record()

    response = client.get(reverse(f"workshop:{name}"), {"search": record.name})

    [row] = BeautifulSoup(response.content, "html.parser").select("tbody tr")
    link = row.select_one("td").a
    assert link["href"] == reverse(f"workshop:{entry}", kwargs={"pk": record.pk})
    assert link.get_text(strip=True) == record.name


def test_first_column_of_the_order_list_leads_to_the_order(client, staff_user, orders):
    client.force_login(staff_user)
    order = orders["müller"]

    response = client.get(reverse("workshop:order-list"), {"search": "jörg"})

    [row] = BeautifulSoup(response.content, "html.parser").select("tbody tr")
    link = row.select_one("td").a
    assert link["href"] == reverse("workshop:order-detail", kwargs={"pk": order.pk})
    assert link.get_text(strip=True) == str(order.pk)


def test_product_range_shows_what_a_product_weighs_and_costs(
    client, staff_user, products
):
    # Ingredients and doughs aren't sold by the piece.
    products["Brötchen"].weight = 80
    products["Brötchen"].save()
    ProductPrice.objects.create(
        product=products["Brötchen"], price=Money("0.45", "EUR")
    )
    client.force_login(staff_user)

    def cells(name, search):
        response = client.get(reverse(f"workshop:{name}"), {"search": search})
        soup = BeautifulSoup(response.content, "html.parser")
        headers = [th.get_text(strip=True) for th in soup.select("thead th")]
        values = [td.get_text(" ", strip=True) for td in soup.select("tbody tr td")]
        return dict(zip(headers, values))

    assert cells("recipe-list", "brötchen") == {
        "Name": "Brötchen Abo",
        "Beschreibung": "—",
        "Kategorie": "Bread",
        "Gewicht": "80\xa0g",
        "Preis": "0,45\xa0€",
        "": "Bearbeiten Löschen",
    }
    assert cells("product-list", "roggen") == {
        "Name": "Roggenmehl",
        "Beschreibung": "—",
        "Kategorie": "Rye",
        "Verwendet in": "—",
        "": "Bearbeiten Löschen",
    }


def test_ingredient_list_counts_the_recipes_an_ingredient_is_in(
    client, staff_user, products
):
    # Roggenmehl is in Brötchen and Käsestange, Salz in Brötchen only. The
    # copy of Brötchen for a production plan isn't another recipe.
    add(products["Brötchen"], products["Roggenmehl"], 50)
    add(products["Brötchen"], products["Salz"], 1)
    add(products["Käsestange"], products["Roggenmehl"], 60)
    Product.duplicate(Product.objects.get(pk=products["Brötchen"].pk))
    ProductFactory(name="Zimt")
    client.force_login(staff_user)
    url = reverse("workshop:product-list")

    response = client.get(url)

    assert [
        (row.record.name, row.record.used_in)
        for row in response.context["table"].paginated_rows
    ] == [("Roggenmehl", 2), ("Salz", 1), ("Zimt", 0)]
    assert names(client.get(url, {"sort": "-used_in"}))[0] == "Roggenmehl"


def detail_url(customer):
    return reverse("workshop:customer-detail", kwargs={"pk": customer.pk})


def test_anonymous_user_is_redirected_to_login_from_customer_detail(client, orders):
    response = client.get(detail_url(orders["müller"].customer))

    assert response.status_code == 302
    assert response.url.startswith(reverse("account_login"))


def test_customer_cannot_see_customer_detail(client, orders):
    client.force_login(UserFactory(is_staff=False))

    response = client.get(detail_url(orders["müller"].customer))

    assert response.status_code == 403


def test_customer_detail_shows_the_orders_of_the_customer_newest_first(
    client, staff_user, orders
):
    customer = orders["müller"].customer
    later = CustomerOrderFactory(
        customer=customer,
        production_day=orders["nguyen"].production_day,
        point_of_sale=orders["müller"].point_of_sale,
    )
    client.force_login(staff_user)

    response = client.get(detail_url(customer))

    assert response.status_code == 200
    assert list(response.context["orders"]) == [later, orders["müller"]]
    soup = BeautifulSoup(response.content, "html.parser")
    assert [a["href"] for a in soup.select("tbody tr td:first-child a")] == [
        reverse("workshop:order-detail", kwargs={"pk": order.pk})
        for order in [later, orders["müller"]]
    ]
    # One filled button, deleting is in the menu.
    head = soup.select_one(".page-head")
    assert [a["href"] for a in head.select("a.btn-primary")] == [
        reverse("workshop:customer-update", kwargs={"pk": customer.pk})
    ]
    assert [a["href"] for a in head.select(".dropdown-menu a")] == [
        reverse("workshop:customer-delete", kwargs={"pk": customer.user.pk})
    ]
    assert [a["href"] for a in head.select(".page-back a")] == [
        reverse("workshop:customer-list")
    ]


@pytest.fixture
def entries(orders):
    """What the pages of an entry are opened with: an order of Jörg Müller
    at the Hofladen, who is in the group Stammkunden."""
    order = orders["müller"]
    group = Group.objects.create(name="Stammkunden")
    order.customer.user.groups.add(group)
    return {
        "order-detail": order.pk,
        "group-detail": group.pk,
        "point-of-sale-detail": order.point_of_sale_id,
        "order-delete": order.pk,
        "group-delete": group.pk,
        "point-of-sale-delete": order.point_of_sale_id,
        "customer-delete": order.customer.user_id,
        "customer-update": order.customer_id,
        "order-update": order.pk,
    }


ENTRY_PAGES = [
    "order-detail",
    "group-detail",
    "point-of-sale-detail",
    "order-delete",
    "group-delete",
    "point-of-sale-delete",
    "customer-delete",
    "customer-update",
    "order-update",
]


@pytest.mark.parametrize("name", ENTRY_PAGES)
def test_anonymous_user_is_redirected_to_login_from_entry_page(client, entries, name):
    response = client.get(reverse(f"workshop:{name}", kwargs={"pk": entries[name]}))

    assert response.status_code == 302
    assert response.url.startswith(reverse("account_login"))


@pytest.mark.parametrize("name", ENTRY_PAGES)
def test_customer_cannot_see_entry_page(client, entries, name):
    client.force_login(UserFactory(is_staff=False))

    response = client.get(reverse(f"workshop:{name}", kwargs={"pk": entries[name]}))

    assert response.status_code == 403


def crumbs(response):
    soup = BeautifulSoup(response.content, "html.parser")
    return [(a.get_text(strip=True), a["href"]) for a in soup.select(".page-back a")]


def test_order_detail_shows_the_order_and_leads_to_its_form(
    client, staff_user, entries, orders
):
    order = orders["müller"]
    client.force_login(staff_user)

    response = client.get(reverse("workshop:order-detail", kwargs={"pk": order.pk}))

    assert response.status_code == 200
    assert crumbs(response) == [("Bestellungen", reverse("workshop:order-list"))]
    soup = BeautifulSoup(response.content, "html.parser")
    assert [
        li.get_text(" ", strip=True) for li in soup.select(".detail-positions li")
    ] == ["2 x Brötchen"]
    assert [a["href"] for a in soup.select(".page-head a.btn-primary")] == [
        reverse("workshop:order-update", kwargs={"pk": order.pk})
    ]
    assert [a["href"] for a in soup.select(".page-head .dropdown-menu a")] == [
        reverse("workshop:order-delete", kwargs={"pk": order.pk})
    ]


def test_group_detail_lists_the_customers_of_the_group(client, staff_user, entries):
    client.force_login(staff_user)

    response = client.get(
        reverse("workshop:group-detail", kwargs={"pk": entries["group-detail"]})
    )

    assert response.status_code == 200
    assert [customer.user.username for customer in response.context["members"]] == [
        "müller"
    ]


def test_point_of_sale_detail_counts_its_customers_and_orders(
    client, staff_user, entries
):
    client.force_login(staff_user)
    pk = entries["point-of-sale-detail"]

    response = client.get(reverse("workshop:point-of-sale-detail", kwargs={"pk": pk}))

    soup = BeautifulSoup(response.content, "html.parser")
    assert [
        (a["href"], a.get_text(strip=True)) for a in soup.select(".detail-list dd a")
    ] == [
        (reverse("workshop:customer-list") + f"?point_of_sale={pk}", "0"),
        # Jörg Müller and Zoë O'Neil ordered to the Hofladen.
        (reverse("workshop:order-list") + f"?point_of_sale={pk}", "2"),
    ]


@pytest.mark.parametrize(
    "name, cancel",
    [
        ("order-update", "order-detail"),
        ("order-delete", "order-detail"),
        ("group-delete", "group-detail"),
        ("customer-update", "customer-detail"),
    ],
)
def test_cancel_of_an_entry_form_leads_back_to_the_entry(
    client, staff_user, entries, name, cancel
):
    client.force_login(staff_user)
    pk = entries[name]

    response = client.get(reverse(f"workshop:{name}", kwargs={"pk": pk}))

    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.select_one(".form-actions a")["href"] == reverse(
        f"workshop:{cancel}", kwargs={"pk": pk}
    )
    # The way to the page: the list, then the entry.
    assert crumbs(response)[-1][1] == reverse(f"workshop:{cancel}", kwargs={"pk": pk})
    assert len(crumbs(response)) == 2


def test_cancel_of_an_order_form_opened_from_a_day_leads_back_to_the_day(
    client, staff_user, orders
):
    order = orders["müller"]
    day_url = reverse(
        "workshop:production-day-detail", kwargs={"pk": order.production_day_id}
    )
    client.force_login(staff_user)

    response = client.get(
        reverse("workshop:order-update", kwargs={"pk": order.pk}), {"next": day_url}
    )

    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.select_one(".form-actions a")["href"] == day_url


def test_deleting_a_group_from_its_confirmation_page(client, staff_user, entries):
    client.force_login(staff_user)
    url = reverse("workshop:group-delete", kwargs={"pk": entries["group-delete"]})

    page = client.get(url)

    assert 'class="btn btn-danger"' in page.content.decode()

    response = client.post(url)

    assert response.status_code == 302
    assert response.url == reverse("workshop:group-list")
    assert not Group.objects.filter(name="Stammkunden").exists()


def test_product_page_has_a_recipe_tab_and_a_product_tab(client, staff_user, products):
    product = products["Brötchen"]
    ProductPrice.objects.create(product=product, price=Money("0.45", "EUR"))
    client.force_login(staff_user)

    response = client.get(reverse("workshop:product-detail", kwargs={"pk": product.pk}))

    soup = BeautifulSoup(response.content, "html.parser")
    assert [
        (tab.get_text(strip=True), tab["data-bs-target"], "active" in tab["class"])
        for tab in soup.select(".product-tabs .nav-link")
    ] == [("Rezept", "#recipe", True), ("Produkt", "#product", False)]
    # The recipe is worked on in the first tab, the shop's details are in
    # the second.
    assert soup.select_one("#recipe #recipe-figures") is not None
    assert soup.select_one("#product .product-facts") is not None
    # Category, price and abo stay in sight under the title.
    assert [
        chip.get_text(" ", strip=True)
        for chip in soup.select(".product-head-chips .list-chip")
    ] == ["Bread", "0,45\xa0€", "Abo"]


def test_production_day_form_marks_the_days_that_exist(client, staff_user, tenant_db):
    edited = ProductionDayFactory(day_of_sale=date(2031, 3, 4))
    ProductionDayFactory(day_of_sale=date(2031, 3, 11))
    client.force_login(staff_user)

    response = client.get(
        reverse("workshop:production-day-update", kwargs={"pk": edited.pk})
    )

    # The day that is edited can keep its date, the other one is taken.
    assert response.context["taken_days"] == ["11.03.2031"]
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.select_one("#id_day_of_sale")["value"] == "04.03.2031"
    assert soup.select_one("#taken-days").string == '["11.03.2031"]'


@pytest.mark.parametrize("day_of_sale", ["18.03.2031", "2031-03-18"])
def test_production_day_form_takes_the_date_of_the_calendar_and_the_iso_date(
    client, staff_user, tenant_db, production_day_form_data, day_of_sale
):
    client.force_login(staff_user)
    data = production_day_form_data(date(2031, 3, 18), [])
    data["day_of_sale"] = day_of_sale

    response = client.post(reverse("workshop:production-day-add"), data)

    assert response.status_code == 302
    assert list(ProductionDay.objects.values_list("day_of_sale", flat=True)) == [
        date(2031, 3, 18)
    ]


def test_order_list_offers_the_production_days_in_a_calendar(
    client, staff_user, orders
):
    client.force_login(staff_user)
    day = orders["müller"].production_day

    response = client.get(reverse("workshop:order-list"), {"production_day": day.pk})

    assert order_keys(response, orders) == ["müller"]
    soup = BeautifulSoup(response.content, "html.parser")
    # The calendar shows the chosen day, the filter keeps sending its pk.
    assert soup.select_one("[data-day-picker]")["value"] == "03.12.2030"
    assert soup.select_one("input[type=hidden][name=production_day]")["value"] == str(
        day.pk
    )
    assert json.loads(soup.select_one("#day-filter-days").string) == {
        "03.12.2030": day.pk,
        "14.01.2031": orders["nguyen"].production_day_id,
    }


def test_anonymous_user_is_redirected_to_login_from_the_profile(client, tenant_db):
    response = client.get(reverse("users:update"))

    assert response.status_code == 302


def test_staff_profile_shows_its_forms_as_tabs(client, staff_user):
    client.force_login(staff_user)

    response = client.get(reverse("users:update"))

    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    tabs = [
        (tab["data-bs-target"], "active" in tab["class"])
        for tab in soup.select("[data-hash-tabs] .nav-link")
    ]
    assert tabs[0] == ("#details", True)
    assert [target for target, _active in tabs if target != "#newsletter"] == [
        "#details",
        "#email",
        "#password",
        "#account",
    ]


def test_staff_profile_opens_the_tab_of_the_form_that_is_invalid(client, staff_user):
    client.force_login(staff_user)

    response = client.post(
        reverse("users:update"),
        {
            "action": "change_password",
            "oldpassword": "wrong",
            "password1": "a-new-password-1",
            "password2": "another-password-2",
        },
    )

    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert [tab["id"] for tab in soup.select("[data-hash-tabs] .nav-link.active")] == [
        "password-tab"
    ]
    assert soup.select_one("#password.show.active") is not None
