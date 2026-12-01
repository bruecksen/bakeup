import django_filters
import django_tables2 as tables
from django import forms
from django.contrib.auth.models import Group
from django.db.models import Count, Q
from django.db.models.functions import Lower, TruncMonth
from django.urls import reverse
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
from bakeup.workshop.templatetags.workshop_tags import clever_unit

NUMBER_ATTRS = {"th": {"class": "col-number"}, "td": {"class": "col-number"}}
WRAP_ATTRS = {"td": {"class": "col-wrap"}}
# A name wraps instead of pushing the other columns out of the table.
NAME_ATTRS = {"td": {"class": "col-name"}}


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


class ProductionDayPicker(forms.Select):
    """A production day chosen in a calendar instead of a long list: only
    the days that exist can be picked (data-day-filter in project.js). The
    value stays the pk of the day."""

    template_name = "workshop/widgets/production_day_picker.html"

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        days = {
            day.strftime("%d.%m.%Y"): pk
            for pk, day in self.choices.queryset.values_list("pk", "day_of_sale")
        }
        selected = str(value) if value else ""
        context["days"] = days
        context["selected"] = selected
        context["selected_day"] = next(
            (day for day, pk in days.items() if str(pk) == selected), ""
        )
        return context


class NameSearchFilter(django_filters.FilterSet):
    """The search of a list that is found by its name only."""

    search = django_filters.filters.CharFilter(
        field_name="name", lookup_expr="icontains", label=_("Search")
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
    name = tables.TemplateColumn(
        template_name="tables/product_name_column.html", attrs=NAME_ATTRS
    )
    description = TruncatedColumn()
    category = tables.Column(accessor="category__name", verbose_name=_("Category"))
    weight = tables.Column(attrs=NUMBER_ATTRS)
    price = tables.Column(
        accessor="sale_price__price",
        verbose_name=_("Price"),
        orderable=False,
        attrs=NUMBER_ATTRS,
    )
    # In how many recipes an ingredient or a dough is: what is still needed
    # and what can go.
    used_in = tables.Column(
        verbose_name=_("Used in"), attrs=NUMBER_ATTRS, empty_values=(None, 0)
    )
    action = actions_column("tables/product_action_column.html")

    class Meta:
        model = Product
        fields = ("name", "description", "category")

    def render_weight(self, value):
        return clever_unit(value)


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
        queryset=Customer.objects.select_related("user").order_by(
            Lower("user__last_name")
        ),
        empty_label=_("Select a customer"),
        # Too many to scroll through, searched by typing (project.js).
        widget=forms.Select(attrs={"data-typeahead": ""}),
    )
    production_day = django_filters.ModelChoiceFilter(
        queryset=ProductionDay.objects.all(),
        empty_label=_("Select a production day"),
        widget=ProductionDayPicker,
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
    # The first column of a list leads to its entry.
    number = tables.LinkColumn(
        "workshop:order-detail",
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
    # The sum of the positions, counted with the orders of the list
    # (for_order_list) and not once more for every row.
    price_total = tables.TemplateColumn(
        "{% if record.list_price_total %}{{ record.list_price_total }} €{% endif %}",
        accessor="list_price_total",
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
        "{{ record.notes.all.0.content|default:'' }}",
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
    name = tables.LinkColumn("workshop:group-detail", args=[A("pk")])
    token = tables.TemplateColumn(
        template_name="tables/group_token_column.html",
        verbose_name=_("Signup url"),
    )
    user_count = tables.Column(verbose_name=_("Users"), attrs=NUMBER_ATTRS)
    actions = actions_column("tables/group_actions_column.html")

    class Meta:
        model = Group
        fields = ("name", "token")


class CustomerTable(tables.Table):
    # The name leads to the customer, the number is a column of the export.
    customer_number = tables.Column(verbose_name="#", visible=False)
    # The name with the email under it, the export has a column for each.
    name = tables.TemplateColumn(
        template_name="tables/customer_name_column.html",
        verbose_name=_("Name"),
        order_by=("user__last_name", "user__first_name"),
        exclude_from_export=True,
    )
    email = tables.Column(
        accessor="user__email", verbose_name=_("eMail"), visible=False
    )
    first_name = tables.Column(accessor="user__first_name", visible=False)
    last_name = tables.Column(accessor="user__last_name", visible=False)
    date_joined = tables.DateColumn(accessor="user__date_joined")
    first_order_date = tables.DateColumn(verbose_name=_("First order"))
    is_active = tables.BooleanColumn(accessor="user__is_active", visible=False)
    inactive = tables.TemplateColumn(
        template_name="tables/customer_inactive_column.html",
        verbose_name="",
        orderable=False,
        exclude_from_export=True,
    )
    abos = tables.TemplateColumn(
        template_name="tables/customer_abos_column.html",
        verbose_name="Abos",
        exclude_from_export=True,
        orderable=False,
    )
    actions = actions_column("tables/customer_actions_column.html")
    street = tables.Column(visible=False)
    postal_code = tables.Column(visible=False)
    city = tables.Column(visible=False)
    telephone_number = tables.Column(visible=False)

    class Meta:
        model = Customer
        fields = ("point_of_sale",)
        sequence = (
            "customer_number",
            "name",
            "email",
            "first_name",
            "last_name",
            "date_joined",
            "first_order_date",
            "is_active",
            "inactive",
            "point_of_sale",
            "abos",
            "actions",
            "...",
        )

    def value_street(self, record):
        return "{} {}".format(record.street, record.street_number)


class CustomerFilter(django_filters.FilterSet):
    abo_product = django_filters.ModelChoiceFilter(
        method="filter_abo_products",
        queryset=Product.objects.filter(is_recurring=True, is_sellable=True),
        empty_label=_("Select a subscription product"),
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


class PointOfSaleFilter(django_filters.FilterSet):
    search = django_filters.filters.CharFilter(
        method="filter_search", label=_("Search")
    )

    def filter_search(self, queryset, name, value):
        return queryset.filter(
            Q(name__icontains=value)
            | Q(short_name__icontains=value)
            | Q(city__icontains=value)
        )


class PointOfSaleTable(tables.Table):
    name = tables.TemplateColumn(
        template_name="tables/point_of_sale_name_column.html", attrs=NAME_ATTRS
    )
    customers = tables.Column(
        accessor="customer_count", verbose_name=_("Customers"), attrs=NUMBER_ATTRS
    )
    actions = actions_column("tables/point_of_sale_actions_column.html")

    class Meta:
        model = PointOfSale
        fields = ("name", "short_name", "city", "customers")


class CustomerOrderTemplateTable(tables.Table):
    name = tables.LinkColumn("workshop:product-detail", args=[A("pk")])
    max_recurring_order_qty = tables.Column(attrs=NUMBER_ATTRS)
    abo_count = tables.TemplateColumn(
        "<a href='{% url 'workshop:customer-list'"
        " %}?abo_product={{record.pk}}'>{{record.abo_count}}</a>",
        verbose_name=_("Subscriptions"),
        orderable=False,
        attrs=NUMBER_ATTRS,
    )
    abo_qty_count = tables.Column(
        empty_values=(),
        verbose_name=_("Quantity"),
        orderable=False,
        attrs=NUMBER_ATTRS,
    )

    class Meta:
        model = Product
        fields = ("name", "max_recurring_order_qty")

    def render_abo_qty_count(self, value, record):
        return record.abo_sum


class CategoryTable(tables.Table):
    """The categories as the tree they are: in the order of the tree, a
    child indented under its parent, so the columns don't sort."""

    name = tables.TemplateColumn(template_name="tables/category_name_column.html")
    products = tables.Column(
        empty_values=(), verbose_name=_("Products"), attrs=NUMBER_ATTRS
    )
    actions = actions_column("tables/category_actions_column.html")

    class Meta:
        model = Category
        fields = ("name",)
        orderable = False

    def get_product_counts(self):
        """The products of every category with the ones of its descendants,
        counted once for the whole tree instead of once per row."""
        if not hasattr(self, "_product_counts"):
            own = dict(
                Product.objects.filter(category__isnull=False)
                .values_list("category")
                .annotate(count=Count("pk"))
            )
            paths = dict(Category.objects.values_list("pk", "path"))
            self._product_counts = {
                pk: sum(
                    count
                    for other, count in own.items()
                    if paths.get(other, "").startswith(path)
                )
                for pk, path in paths.items()
            }
        return self._product_counts

    def render_products(self, record):
        return format_html(
            '<a href="{}?all=1&amp;category={}">{}</a>',
            reverse("workshop:product-list"),
            record.pk,
            self.get_product_counts().get(record.pk, 0),
        )


class TagTable(tables.Table):
    name = tables.LinkColumn("workshop:tag-update", args=[A("pk")])
    num_times = tables.TemplateColumn(
        template_name="tables/tag_products_column.html",
        verbose_name=_("Products"),
        attrs=NUMBER_ATTRS,
    )
    actions = actions_column("tables/tag_actions_column.html")

    class Meta:
        model = Tag
        fields = ("name",)
