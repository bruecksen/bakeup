import django_filters
import django_tables2 as tables
from django import forms
from django.conf import settings
from django.contrib.auth.models import Group
from django.db.models import Q
from django.db.models.functions import Lower, TruncMonth
from django.utils import formats
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django_tables2.utils import A
from taggit.models import Tag

from bakeup.shop.models import (
    Customer,
    CustomerOrder,
    CustomerOrderTemplatePosition,
    PointOfSale,
    ProductionDay,
)
from bakeup.workshop.models import Category, Product, ProductionPlan

NUMBER_ATTRS = {"th": {"class": "col-number"}, "td": {"class": "col-number"}}
WRAP_ATTRS = {"td": {"class": "col-wrap"}}


def actions_column(template_name):
    """The ⋮ menu of a row, the last column. It sticks to the edge of a
    table that scrolls sideways."""
    return tables.TemplateColumn(
        template_name=template_name,
        verbose_name="",
        orderable=False,
        exclude_from_export=True,
        attrs={"th": {"class": "col-actions"}, "td": {"class": "col-actions"}},
    )


class TruncatedColumn(tables.Column):
    """Long text on one line, cut off, with all of it as the title."""

    def render(self, value):
        return format_html(
            '<span class="cell-truncate" title="{}">{}</span>', value, value
        )


class ProductFilter(django_filters.FilterSet):
    category = django_filters.ModelChoiceFilter(
        queryset=Category.objects.all(),
        method="category_filter",
        empty_label=_("Select category"),
    )
    tag = django_filters.ModelChoiceFilter(
        queryset=Tag.objects.all(),
        method="tag_filter",
        empty_label=_("Select tag"),
    )
    search = django_filters.filters.CharFilter(
        method="filter_search", label=_("Search")
    )

    class Meta:
        model = Product
        fields = ("category",)

    def category_filter(self, queryset, name, value):
        return queryset.filter(category__path__startswith=value.path)

    def tag_filter(self, queryset, name, value):
        return queryset.filter(tags__name__in=[value])

    def filter_search(self, queryset, name, value):
        return queryset.filter(
            Q(name__icontains=value) | Q(description__icontains=value)
        )


class ProductTable(tables.Table):
    pk = tables.LinkColumn("workshop:product-detail", args=[A("pk")], verbose_name="#")
    name = tables.LinkColumn("workshop:product-detail", args=[A("pk")])
    action = tables.TemplateColumn(
        template_name="tables/product_action_column.html", verbose_name=""
    )

    class Meta:
        model = Product
        fields = ("pk", "name", "description", "category", "is_recurring")


class ProductionPlanTable(tables.Table):
    pk = tables.LinkColumn(
        "workshop:production-plan-detail", args=[A("pk")], verbose_name="#"
    )
    action = tables.TemplateColumn(
        template_name="tables/production_plan_action_column.html", verbose_name=""
    )
    product = tables.TemplateColumn("#{{ record.product.pk }} {{ record.product }}")

    class Meta:
        model = Product
        fields = ("pk", "start_date", "product", "quantity", "duration")


class CustomerOrderFilter(django_filters.FilterSet):
    customer = django_filters.ModelChoiceFilter(
        queryset=Customer.objects.all().order_by(Lower("user__last_name")),
        empty_label=_("Select a customer"),
    )
    production_day = django_filters.ModelChoiceFilter(
        queryset=ProductionDay.objects.all(), empty_label=_("Select a production day")
    )
    point_of_sale = django_filters.ModelChoiceFilter(
        queryset=PointOfSale.objects.all(), empty_label=_("Select a point of sale")
    )
    month = django_filters.ChoiceFilter(
        method="filter_by_month",
        label=_("Month"),
        empty_label=_("Select a month"),
    )
    search = django_filters.filters.CharFilter(
        method="filter_search", label=_("Search")
    )

    class Meta:
        model = CustomerOrder
        fields = ("production_day", "point_of_sale", "customer", "month")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Get distinct year-month combinations from production days with orders
        months = (
            ProductionDay.objects.filter(customer_orders__isnull=False)
            .annotate(month=TruncMonth("day_of_sale"))
            .values_list("month", flat=True)
            .distinct()
            .order_by("-month")
        )

        # Format choices as (YYYY-MM, Month Year)
        month_choices = [
            (month.strftime("%Y-%m"), formats.date_format(month, "F Y"))
            for month in months
            if month
        ]

        self.filters["month"].extra["choices"] = month_choices

    def filter_by_month(self, queryset, name, value):
        if value:
            year, month = value.split("-")
            return queryset.filter(
                production_day__day_of_sale__year=year,
                production_day__day_of_sale__month=month,
            )
        return queryset

    def filter_search(self, queryset, name, value):
        return queryset.filter(
            Q(customer__user__first_name__icontains=value)
            | Q(customer__user__last_name__icontains=value)
            | Q(customer__user__email__icontains=value)
        )


class CustomerOrderTable(tables.Table):
    # The first column of a list leads to its entry, an order has no page
    # but its form.
    number = tables.LinkColumn(
        "workshop:order-update",
        args=[A("pk")],
        accessor="pk",
        verbose_name="#",
        exclude_from_export=True,
    )
    production_day = tables.LinkColumn(
        "workshop:production-day-detail",
        args=[A("production_day__pk")],
        verbose_name=_("Production Day"),
    )
    customer = tables.TemplateColumn(
        template_name="tables/customer_order_customer_column.html",
        verbose_name=_("Customer"),
    )
    # Shown under the customer, a column of its own only in the export.
    email = tables.TemplateColumn(
        "{{ record.customer.user.email }}",
        verbose_name=_("eMail"),
        orderable=False,
        visible=False,
    )
    positions = tables.TemplateColumn(
        template_name="tables/customer_order_positions_column.html",
        verbose_name=_("Positions"),
        orderable=False,
    )
    price_total = tables.TemplateColumn(
        "{% if record.price_total %}{{ record.price_total }} €{% endif %}",
        verbose_name=_("Sum"),
        orderable=False,
        attrs=NUMBER_ATTRS,
    )
    collected = tables.TemplateColumn(
        template_name="tables/customer_order_collected_column.html",
        verbose_name=_("Collected"),
        orderable=False,
        attrs={"th": {"class": "text-center"}, "td": {"class": "text-center"}},
    )
    # Shown as a badge in the customer column, a column of its own only in the
    # export.
    first_order = tables.Column(
        empty_values=(), verbose_name=_("First order"), visible=False
    )
    actions = actions_column("tables/customer_order_actions_column.html")
    note = tables.TemplateColumn(
        "{{ record.notes.first.content|default:'' }}",
        verbose_name=_("Note"),
        orderable=False,
        attrs=WRAP_ATTRS,
    )

    class Meta:
        model = CustomerOrder
        order_by = "production_day, -created"
        fields = (
            "production_day",
            "customer",
            "email",
            "point_of_sale",
            "positions",
            "price_total",
            "note",
            "first_order",
        )
        sequence = ("number", "...")

    def value_customer(self, record):
        return record.customer or ""

    def value_collected(self, record):
        return "x" if record.is_picked_up else ""

    def value_first_order(self, record):
        return "x" if record.is_first_order else ""

    def value_positions(self, value):
        return "\n".join(
            [
                "{}x {}{}".format(
                    position.quantity,
                    position.product,
                    " {}".format(position.price_total) if position.price_total else "",
                )
                for position in value.all()
            ]
        )


class ProductionDayExportTable(tables.Table):
    last_name = tables.TemplateColumn(
        "{{ record.customer.user.last_name }}", verbose_name=_("Last Name")
    )
    first_name = tables.TemplateColumn(
        "{{ record.customer.user.first_name }}", verbose_name=_("First Name")
    )
    email = tables.TemplateColumn(
        "{{ record.customer.user.email }}", verbose_name=_("eMail")
    )
    phone = tables.TemplateColumn(
        "{{ record.customer.telephone_number|default:'' }}", verbose_name=_("phone")
    )

    class Meta:
        model = CustomerOrder
        fields = ()


class GroupTable(tables.Table):
    token = tables.TemplateColumn(
        "{% load workshop_tags %}{% token_url record.token %}",
        verbose_name=_("Signup url"),
    )
    user_count = tables.Column(empty_values=(), verbose_name=_("Users"))
    actions = tables.TemplateColumn(
        template_name="tables/group_actions_column.html", verbose_name=""
    )

    class Meta:
        model = Group
        fields = ("name", "token")

    def render_user_count(self, value, record):
        return record.user_set.count()


class CustomerTable(tables.Table):
    customer_number = tables.Column(verbose_name="#", order_by="pk")
    email = tables.LinkColumn(
        "workshop:customer-detail",
        args=[A("pk")],
        text=lambda record: record.user.email,
        verbose_name=_("eMail"),
        order_by="user__email",
    )
    abos = tables.TemplateColumn(
        template_name="tables/customer_abos_column.html",
        verbose_name="Abos",
        exclude_from_export=True,
        orderable=False,
    )
    actions = tables.TemplateColumn(
        template_name="tables/customer_actions_column.html",
        verbose_name="",
        exclude_from_export=True,
    )
    street = tables.Column(visible=False)
    postal_code = tables.Column(visible=False)
    city = tables.Column(visible=False)
    telephone_number = tables.Column(visible=False)
    first_order_date = tables.DateColumn(verbose_name=_("First order"))

    class Meta:
        model = Customer
        fields = (
            "customer_number",
            "email",
            "user__first_name",
            "user__last_name",
            "user__date_joined",
            "first_order_date",
            "user__is_active",
            "point_of_sale",
            "abos",
        )

    def value_street(self, record):
        return "{} {}".format(record.street, record.street_number)


class CustomerFilter(django_filters.FilterSet):
    meta_product = django_filters.ModelChoiceFilter(
        method="filter_meta_products",
        queryset=Product.objects.filter(
            category__name__iexact=settings.META_PRODUCT_CATEGORY_NAME
        ),
        empty_label="Select Meta Product",
    )
    abo_product = django_filters.ModelChoiceFilter(
        method="filter_abo_products",
        queryset=Product.objects.filter(is_recurring=True, is_sellable=True),
        empty_label="Select Abo Product",
    )
    point_of_sale = django_filters.ModelChoiceFilter(
        queryset=PointOfSale.objects.all(), empty_label=_("Select a point of sale")
    )
    search = django_filters.filters.CharFilter(
        method="filter_search", label=_("Search")
    )
    group = django_filters.ModelChoiceFilter(
        method="filter_group",
        queryset=Group.objects.all(),
        empty_label=_("Select a group"),
    )

    class Meta:
        model = Customer
        fields = ("point_of_sale",)

    # def filter_meta_products(self, queryset, name, value):
    #     return queryset.filter(order_templates__positions__product=value)

    def filter_abo_products(self, queryset, name, value):
        return queryset.filter(
            pk__in=CustomerOrderTemplatePosition.objects.active()
            .filter(product=value)
            .values_list("order_template__customer", flat=True)
            .distinct()
        )

    def filter_group(self, queryset, name, value):
        return queryset.filter(user__groups=value)

    def filter_search(self, queryset, name, value):
        return queryset.filter(
            Q(user__first_name__icontains=value)
            | Q(user__last_name__icontains=value)
            | Q(user__email__icontains=value)
        )


class ProductionPlanFilter(django_filters.FilterSet):
    state = django_filters.MultipleChoiceFilter(
        choices=ProductionPlan.State.choices, widget=forms.CheckboxSelectMultiple
    )
    production_day = django_filters.ModelChoiceFilter(
        queryset=ProductionDay.objects.all(), empty_label=_("Select a production day")
    )

    class Meta:
        model = ProductionPlan
        fields = ("production_day",)


class PointOfSaleTable(tables.Table):
    name = tables.LinkColumn("workshop:point-of-sale-update", args=[A("pk")])
    customers = tables.TemplateColumn(
        "{{ record.get_customer_count }}", verbose_name=_("Customers")
    )
    actions = tables.TemplateColumn(
        template_name="tables/point_of_sale_actions_column.html",
        verbose_name="",
        exclude_from_export=True,
    )

    class Meta:
        model = PointOfSale
        order_by = "production_day"
        fields = (
            "name",
            "short_name",
            "city",
            "is_primary",
            "is_internal",
            "customers",
            "actions",
        )


class CustomerOrderTemplateTable(tables.Table):
    # token = tables.TemplateColumn(
    #     "{% load workshop_tags %}{% token_url record.token %}",
    #     verbose_name=_("Signup url"),
    # )
    abo_count = tables.TemplateColumn(
        "<a href='{% url 'workshop:customer-list'"
        " %}?abo_product={{record.pk}}'>{{record.abo_count}}</a>",
        verbose_name=_("Subscriptions"),
    )
    abo_qty_count = tables.Column(empty_values=(), verbose_name=_("Quantity"))
    # actions = tables.TemplateColumn(
    #     template_name="tables/group_actions_column.html", verbose_name=""
    # )

    class Meta:
        model = Product
        fields = ("name", "max_recurring_order_qty")

    # def render_user_count(self, value, record):
    #     return record.customerorderposition_positions.count()

    def render_abo_qty_count(self, value, record):
        return record.abo_sum
