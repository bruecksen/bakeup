import collections
import functools
import logging
import operator
from datetime import datetime
from decimal import Decimal
from functools import partial

from django.conf import settings
from django.contrib import messages
from django.contrib.contenttypes.fields import GenericRelation
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage
from django.db import connection, models, transaction
from django.db.models import (
    Count,
    Exists,
    F,
    Min,
    OuterRef,
    Q,
    Subquery,
    Sum,
    Value,
    prefetch_related_objects,
)
from django.db.models.functions import Coalesce, NullIf, TruncWeek
from django.template import Context, Template
from django.template.loader import render_to_string
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.dates import WEEKDAYS
from django.utils.safestring import SafeString
from django.utils.translation import gettext_lazy as _
from djmoney.models.fields import MoneyField
from djmoney.money import Money

from bakeup.contrib.models import Note
from bakeup.core.models import CommonBaseClass
from bakeup.workshop.models import (
    Category,
    Product,
    ProductionPlan,
    VatRate,
    prefetch_recipe_trees,
)

logger = logging.getLogger(__name__)

DAYS_OF_WEEK = (
    (0, "Monday"),
    (1, "Tuesday"),
    (2, "Wednesday"),
    (3, "Thursday"),
    (4, "Friday"),
    (5, "Saturday"),
    (6, "Sunday"),
)


class ProductionDayTemplate(CommonBaseClass):
    day_of_the_week = models.PositiveSmallIntegerField(choices=DAYS_OF_WEEK)
    calendar_week = models.PositiveSmallIntegerField(null=True, blank=True)
    product = models.ForeignKey(
        "workshop.Product",
        on_delete=models.PROTECT,
        related_name="production_day_templates",
        limit_choices_to={"is_sellable": True},
    )
    quantity = models.PositiveSmallIntegerField()


class ProductionDayQuerySet(models.QuerySet):
    def planned(self):
        return self.filter(
            Q(production_day_products__production_plan__state=0)
            | Q(production_day_products__production_plan__isnull=True)
        )

    def published(self):
        return self.filter(production_day_products__is_published=True).distinct()

    def upcoming(self):
        today = timezone.now().date()
        return self.filter(day_of_sale__gte=today).order_by("day_of_sale")

    def past(self):
        today = timezone.now().date()
        return self.filter(day_of_sale__lt=today).order_by("-day_of_sale")

    def available_to_user(self, user):
        return self.filter(
            Q(production_day_products__group__isnull=True)
            | Q(
                production_day_products__group__in=[
                    group.pk for group in user.groups.all()
                ]
            )
        )

    def available(self):
        return self.filter(production_day_products__group__isnull=True)

    @staticmethod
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
            output_field=models.IntegerField(),
        )

    def with_figures(self):
        """The figures of the days of the dashboard in one query: orders,
        pieces, revenue and the share of the published quantity sold, as the
        properties of ProductionDay count them."""
        positions = CustomerOrderPosition.objects.filter(
            order__production_day=OuterRef("pk")
        )
        days = list(
            self.annotate(
                order_count=Count("customer_orders", distinct=True),
                pieces=self._sum_per_day(
                    positions, "order__production_day_id", "quantity"
                ),
                published=self._sum_per_day(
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
                        production_day=OuterRef("pk"),
                        product__sale_prices__isnull=False,
                    )
                ),
            )
        )
        for day in days:
            day.sold = int(day.pieces / day.published * 100) if day.published else 0
            # The bar stops at full, the number says how far over it went.
            day.sold_bar = min(day.sold, 100)
            day.sales = day.sales or 0
        return days

    def with_todo_counts(self):
        """What the things to do of the dashboard ask of each day: its orders,
        those without a point of sale, and its plans by state."""
        root_plans = Q(production_plans__parent_plan__isnull=True)
        return self.annotate(
            order_count=Count("customer_orders", distinct=True),
            orders_without_point=Count(
                "customer_orders",
                filter=Q(customer_orders__point_of_sale__isnull=True),
                distinct=True,
            ),
            plan_count=Count("production_plans", filter=root_plans, distinct=True),
            # Produced as ProductionDay.is_produced has it: plans, and all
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


class ProductionDay(CommonBaseClass):
    day_of_sale = models.DateField(
        unique=True, verbose_name=_("Day of Sale"), db_index=True
    )
    description = models.TextField(blank=True, null=True, verbose_name=_("Description"))
    point_of_sales = models.ManyToManyField(
        "shop.PointOfSale",
        blank=False,
        related_name="production_days",
        verbose_name=_("Point of Sales"),
        help_text=_(
            "Select the point of sales where this production day is available. At least"
            " one must be selected."
        ),
    )

    objects = ProductionDayQuerySet.as_manager()

    # Where a day of the calendar or the day switcher leads: the URL name, its
    # argument for the day, and the part of that page htmx swaps. The plan and
    # the pickup emails are panes of the day page, their URLs open it with
    # that pane. They load the page: htmx gets the plan's pane alone there.
    CALENDAR_LINKS = {
        "day": ("workshop:production-day-detail", "pk", "#production-day-detail"),
        "plan": ("workshop:production-plan-production-day", "pk", None),
        "reminder": ("workshop:production-day-reminder", "production_day", None),
    }

    class Meta:
        ordering = ("-day_of_sale",)

    def __str__(self):
        return "{}".format(self.day_of_sale.strftime("%d.%m.%Y"))

    def get_production_day_production_plan_url(self):
        return reverse(
            "workshop:production-plan-production-day", kwargs={"pk": self.pk}
        )

    def get_absolute_url(self):
        return reverse("workshop:production-day-detail", kwargs={"pk": self.pk})

    def get_orders(self):
        """The orders of the day as the pickup emails list them: by point of
        sale, with the customer to write to."""
        return list(
            self.customer_orders.select_related(
                "customer__user", "point_of_sale"
            ).order_by("point_of_sale__name", "pk")
        )

    def get_section_url(self, link):
        """The page of the day a link of CALENDAR_LINKS leads to."""
        url_name, kwarg, _target = self.CALENDAR_LINKS[link]
        return reverse(url_name, kwargs={kwarg: self.pk})

    def get_tabs(self, active="overview"):
        """The sections of a production day, the tab row of the day page.

        All four are panes of the day page and switch without loading, active
        is the one open when the page comes. The ingredients and the doughs
        are views of the plan, the delivery bill is printed from the orders.

        url is where a link to the section goes from elsewhere, e.g. the
        dashboard: the day page with the hash of the pane, the URLs of the
        plan and the pickup emails open the day page with their pane. No
        queries: the tabs carry no figures, those are in the panes.

        short_label is what a phone shows instead, so the four fit in a row.
        """
        day_url = self.get_absolute_url()
        return [
            {
                "key": key,
                "label": label,
                "short_label": short_label,
                "url": url,
                "is_active": active == key,
            }
            for key, label, short_label, url in [
                ("overview", _("Overview"), "", day_url),
                ("orders", _("Orders"), "", f"{day_url}#orders"),
                (
                    "plan",
                    _("Production plan"),
                    _("Plan"),
                    self.get_section_url("plan"),
                ),
                (
                    "reminder",
                    _("Pickup emails"),
                    _("Emails"),
                    self.get_section_url("reminder"),
                ),
            ]
        ]

    def is_produced(self):
        """The day is baked: it has plans and every one that wasn't cancelled is
        produced."""
        states = set(
            self.production_plans.filter(parent_plan__isnull=True)
            .exclude(state=ProductionPlan.State.CANCELED)
            .values_list("state", flat=True)
        )
        return states == {ProductionPlan.State.PRODUCED}

    def get_phase(self):
        """Where the day stands, from the state of its plans.

        "collecting" until a plan is started: the orders are edited. "handing
        out" once any plan is in production or produced, also when others are
        still planned: the orders are packed and picked up. Cancelled plans
        don't count.
        """
        started = self.production_plans.filter(
            parent_plan__isnull=True,
            state__in=[
                ProductionPlan.State.IN_PRODUCTION,
                ProductionPlan.State.PRODUCED,
            ],
        ).exists()
        return "handing_out" if started else "collecting"

    def has_products_open_for_order(self):
        return self.production_day_products.filter(
            production_plan__isnull=True
        ).exists()

    def has_products_with_price(self):
        return self.production_day_products.filter(
            product__sale_prices__isnull=False
        ).exists()

    def get_random_product_image(self):
        product = (
            self.production_day_products.published()
            .exclude(Q(product__image="") | Q(product__image=None))
            .order_by("?")
            .first()
        )
        if product:
            return product.product.image

    def get_production_state(self):
        states = (
            self.production_plans.filter(parent_plan__isnull=True)
            .values("state")
            .annotate(count=Count("id"))
        )
        for state in states:
            state["label"] = (
                f"#{state['count']} {ProductionPlan.state_display_value(state['state'])}"
            )
            state["css_class"] = ProductionPlan.state_css_class(state["state"])
        return states

    @property
    def calendar_week(self):
        return self.day_of_sale.isocalendar()[1]

    @property
    def year(self):
        return self.day_of_sale.year

    @property
    def is_locked(self):
        return self.customer_orders.exists()

    @property
    def has_production_plan_started(self):
        return self.production_plans.filter(
            parent_plan__isnull=True, state__gt=0
        ).exists()

    @functools.cached_property
    def started_product_ids(self):
        """The products of this day whose production plan is started (or
        produced or canceled), see ProductionPlan.is_locked. Orders of them
        no longer change the production. Kept for the instance: the bulk
        correction asks for every customer."""
        return set(
            self.production_plans.filter(parent_plan__isnull=True, state__gt=0)
            .exclude(product__product_template=None)
            .values_list("product__product_template", flat=True)
        )

    def get_started_production_plan(self, product):
        """The started plan of a product of this day, None while it is
        planned or has no plan."""
        return self.production_plans.filter(
            parent_plan__isnull=True, product__product_template=product, state__gt=0
        ).first()

    def get_ordered_quantity(self, product):
        """How many of a product are ordered on this day, its positions from
        before the start of the production included."""
        return (
            CustomerOrderPosition.objects.filter(order__production_day=self)
            .of_products([product])
            .aggregate(quantity=Sum("quantity"))["quantity"]
            or 0
        )

    @property
    def total_ordered_quantity(self):
        return (
            CustomerOrderPosition.objects.filter(order__production_day=self).aggregate(
                Sum("quantity")
            )["quantity__sum"]
            or 0
        )

    @property
    def total_published_quantity(self):
        return (
            self.production_day_products.filter(is_published=True).aggregate(
                Sum("max_quantity")
            )["max_quantity__sum"]
            or 0
        )

    @property
    def sold_percentage(self):
        if self.total_published_quantity == 0:
            return 0
        return int(self.total_ordered_quantity / self.total_published_quantity * 100)

    @property
    def total_orders(self):
        return self.customer_orders.count()

    @property
    def total_published_ordered_quantity(self):
        return (
            CustomerOrderPosition.objects.filter(
                order__production_day=self,
                product__in=self.production_day_products.filter(
                    is_published=True
                ).values_list("product", flat=True),
            ).aggregate(Sum("quantity"))["quantity__sum"]
            or 0
        )

    @property
    def total_sales(self):
        return (
            CustomerOrderPosition.objects.filter(order__production_day=self).aggregate(
                Sum("price_total")
            )["price_total__sum"]
            or 0
        )

    def delete_stale_production_plans(self):
        # A plan is stale when its product is no longer a product of the day,
        # e.g. after the product of a row was swapped or the row was deleted.
        # Started and produced plans are production history and stay.
        stale_plans = self.production_plans.filter(
            parent_plan=None,
            state__in=[ProductionPlan.State.PLANNED, ProductionPlan.State.CANCELED],
        ).exclude(
            product__product_template__in=self.production_day_products.values("product")
        )
        # One by one: ProductionPlan.delete() also removes the copied product.
        for plan in stale_plans:
            plan.delete()

    def update_production_plan(
        self, product, quantity, state, create_max_quantity, without_recipe=False
    ):
        ProductionPlan.objects.filter(
            product__product_template=product, production_day=self
        ).delete()
        return self._create_production_plan(
            product, quantity, state, create_max_quantity, without_recipe
        )

    def _create_production_plan(
        self, product, quantity, state, create_max_quantity=False, without_recipe=False
    ):
        # product_product_quantity.get('product'), product_quantity.get('total_quantity')
        product_template = product
        if not without_recipe and not product_template.parents.exists():
            # A product without a recipe, e.g. the deposit for a bread bag, isn't
            # produced and gets no plan. A plan from before goes, unless it was
            # started already. without_recipe is the way around it of the
            # create_production_plans_without_recipe command.
            ProductionPlan.objects.filter(
                production_day=self,
                parent_plan=None,
                product__product_template=product_template,
                state__in=[ProductionPlan.State.PLANNED, ProductionPlan.State.CANCELED],
            ).delete()
            return None
        if quantity == 0:
            # if no orders, plan is cancelled
            state = ProductionPlan.State.CANCELED
        production_plan = ProductionPlan.objects.filter(
            production_day=self,
            parent_plan=None,
            product__product_template=product_template,
        )
        if production_plan.exists() and not production_plan.first().is_locked:
            print("plan exists, plan update: {}".format(product_template))
            return self.update_production_plan(
                product_template, quantity, state, create_max_quantity, without_recipe
            )
        elif production_plan.exists():
            # plan is locked no update
            print("plan is locked: {}".format(product_template))
            return production_plan.first()
        print("plan create: {}".format(product_template))
        # this needs to happen before duplicating!
        production_day_product = ProductionDayProduct.objects.get(
            product=product, production_day=self
        )
        product = Product.duplicate(product_template)
        obj = ProductionPlan.objects.create(
            parent_plan=None,
            production_day=self,
            product=product,
            quantity=quantity,
            start_date=self.day_of_sale,
            state=state,
        )
        # raise Exception(product.pk, product_template.pk)
        if quantity > 0:
            ProductionPlan.create_all_child_plans(
                obj, obj.product.parents.all(), quantity_parent=quantity
            )
        production_day_product.production_plan = obj
        production_day_product.save()
        return obj

    def create_or_update_production_plan(
        self, product, state, create_max_quantity=False
    ):
        if create_max_quantity:
            quantity = self.production_day_products.get(product=product).max_quantity
        else:
            positions = CustomerOrderPosition.objects.filter(
                Q(product=product) | Q(product__product_template=product),
                order__production_day=self,
            )
            quantity = (
                positions.values("product", "product__product_template")
                .aggregate(total_quantity=Sum("quantity"))
                .get("total_quantity")
                or 0
            )
        plan = self._create_production_plan(
            product, quantity, state, create_max_quantity
        )
        if positions:
            positions.update(production_plan=plan)
        return plan

    def create_or_update_production_plans(self, state, create_max_quantity=False):
        self.delete_stale_production_plans()
        plans = []
        positions = None
        if create_max_quantity:
            product_quantities = self.production_day_products.values(
                "product", total_quantity=F("max_quantity")
            )
        else:
            positions = CustomerOrderPosition.objects.filter(
                order__production_day=self,
            )
            product_quantities = (
                positions.values("product", "product__product_template")
                .order_by("product")
                .annotate(total_quantity=Sum("quantity"))
            )
        for product_quantity in product_quantities:
            product = Product.objects.get(pk=product_quantity.get("product"))
            plan = self._create_production_plan(
                product,
                product_quantity.get("total_quantity"),
                state,
                create_max_quantity,
            )
            if positions:
                positions.update(production_plan=plan)
            plans.append(plan)
        return plans

    def create_template_orders(self, request, products=None):
        """
        Create the abo orders of this day, for all published products or only
        for the given ones. Returns the positions that were created.
        """
        production_day_products = self.production_day_products.published()
        if products is not None:
            production_day_products = production_day_products.filter(
                product__in=products
            )
        production_day_products = production_day_products.values_list(
            "product", flat=True
        )
        order_templates = (
            CustomerOrderTemplate.objects.active()
            .filter(positions__product__in=production_day_products)
            .distinct()
        )
        created_positions = []
        for order_template in order_templates:
            available_products = production_day_products.available_to_user(
                order_template.customer.user
            )
            customer_order_template_positions = order_template.positions.filter(
                product__in=available_products
            )
            created_positions += (
                CustomerOrderTemplate.create_abo_orders_for_production_days(
                    order_template.customer,
                    customer_order_template_positions,
                    [self],
                    request,
                )
            )
        return created_positions

    def get_ingredient_summary_list(self):
        ingredients = {}
        roots = list(
            self.production_plans.filter(parent_plan__isnull=True).exclude(
                state=ProductionPlan.State.CANCELED
            )
        )
        # The sub plans of all roots in one query, up to four levels down,
        # then root by root as before: the order decides the order of the
        # ingredients in their category.
        root_index = {root.pk: index for index, root in enumerate(roots)}
        ancestors = [
            "parent_plan",
            "parent_plan__parent_plan",
            "parent_plan__parent_plan__parent_plan",
            "parent_plan__parent_plan__parent_plan__parent_plan",
        ]
        child_plans = list(
            ProductionPlan.objects.filter(
                functools.reduce(
                    operator.or_,
                    (Q(**{f"{ancestor}__in": roots}) for ancestor in ancestors),
                )
            )
            .annotate(**{f"ancestor_{n}": F(a) for n, a in enumerate(ancestors)})
            .select_related("product")
        )

        def root_of(child):
            return next(
                root_index[pk]
                for pk in (
                    getattr(child, f"ancestor_{n}") for n in range(len(ancestors))
                )
                if pk in root_index
            )

        child_plans.sort(key=root_of)
        prefetch_recipe_trees([child.product for child in child_plans])
        prefetch_related_objects(
            [row.child for child in child_plans for row in child.product.parents.all()],
            "product_template",
        )
        # The parent category by its treebeard path instead of a get_parent()
        # query per ingredient.
        categories = {category.path: category for category in Category.objects.all()}
        for child in child_plans:
            for ingredient in child.product.get_ingredient_list():
                product = ingredient["product"]
                quantity = ingredient["quantity"]
                category = (
                    categories.get(product.category.path[: -Category.steplen])
                    or product.category
                )
                category = ingredients.setdefault(category, {})
                product_quantity = category.setdefault(product.product_template, 0)
                category_sum = category.setdefault("sum", 0)
                product_quantity = product_quantity + (
                    product.weight_in_base_unit * child.quantity * quantity
                )
                category[product.product_template] = product_quantity
                category_sum = category_sum + (
                    product.weight_in_base_unit * child.quantity * quantity
                )
                category["sum"] = category_sum
        return collections.OrderedDict(
            sorted(ingredients.items(), key=lambda t: t[0].path)
        )

    def update_order_positions_product(self, production_plan_product):
        positions = CustomerOrderPosition.objects.filter(
            Q(product=production_plan_product.product_template)
            | Q(product__product_template=production_plan_product.product_template),
            order__production_day=self,
        )
        positions.update(product=production_plan_product)

    @classmethod
    def get_production_day(cls, user):
        today = datetime.now().date()
        production_day_next = ProductionDayProduct.objects.filter(
            is_published=True, production_day__day_of_sale__gte=today
        )
        production_day_next = production_day_next.available_to_user(user)
        production_day_next = production_day_next.order_by(
            "production_day__day_of_sale"
        ).first()
        if production_day_next:
            return production_day_next.production_day
        return None

    def get_next_production_day(self, user):
        production_day_next = ProductionDayProduct.objects.filter(
            is_published=True, production_day__day_of_sale__gt=self.day_of_sale
        )
        production_day_next = production_day_next.available_to_user(user)
        production_day_next = production_day_next.order_by(
            "production_day__day_of_sale"
        ).first()
        if production_day_next:
            return production_day_next.production_day
        return None

    def get_prev_production_day(self, user):
        production_day_next = ProductionDayProduct.objects.filter(
            is_published=True, production_day__day_of_sale__lt=self.day_of_sale
        )
        production_day_next = production_day_next.available_to_user(user)
        production_day_next = production_day_next.order_by(
            "-production_day__day_of_sale"
        ).first()
        if production_day_next:
            return production_day_next.production_day
        return None


class ProductionDayProductQuerySet(models.QuerySet):
    def available_to_user(self, user):
        return self.filter(
            Q(group__isnull=True)
            | Q(group__in=[group.pk for group in user.groups.all()])
        )

    def available(self):
        return self.filter(group__isnull=True)

    def published(self):
        return self.filter(is_published=True)

    def upcoming(self):
        today = timezone.now().date()
        return self.filter(production_day__day_of_sale__gte=today).order_by(
            "production_day__day_of_sale"
        )

    def planned(self):
        return self.filter(
            Q(production_plan__state=0) | Q(production_plan__isnull=True)
        )

    def with_pictures(self):
        return self.exclude(Q(product__image="") | Q(product__image=None))

    def with_order_quantity(self):
        """The ordered quantity of each, as ProductionDayProduct.get_order_quantity
        counts it, in the same query."""
        ordered = (
            CustomerOrderPosition.objects.filter(
                Q(product=OuterRef("product"))
                | Q(product__product_template=OuterRef("product")),
                order__production_day=OuterRef("production_day"),
            )
            .order_by()
            .values("order__production_day")
            .annotate(total=Sum("quantity"))
            .values("total")
        )
        return self.annotate(order_quantity=Coalesce(Subquery(ordered), 0))

    def get_calendar_products(self, production_days):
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
            self.filter(production_day__in=production_days)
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


class ProductionDayProduct(CommonBaseClass):
    production_day = models.ForeignKey(
        "shop.ProductionDay",
        on_delete=models.CASCADE,
        related_name="production_day_products",
    )
    product = models.ForeignKey(
        "workshop.Product",
        on_delete=models.PROTECT,
        related_name="production_days",
        limit_choices_to={"is_sellable": True},
        verbose_name=_("Product"),
    )
    max_quantity = models.PositiveSmallIntegerField(
        blank=False, null=False, verbose_name=_("Max quantity")
    )
    production_plan = models.ForeignKey(
        "workshop.ProductionPlan", on_delete=models.SET_NULL, blank=True, null=True
    )
    is_published = models.BooleanField(default=False, verbose_name=_("Published?"))
    group = models.ForeignKey(
        "auth.Group",
        blank=True,
        null=True,
        verbose_name=_("Group"),
        on_delete=models.SET_NULL,
    )
    notes = GenericRelation(Note)

    objects = ProductionDayProductQuerySet.as_manager()

    class Meta:
        ordering = ("production_day", "product")
        unique_together = ["production_day", "product"]

    def __str__(self):
        return "{}: {}".format(self.production_day, self.product)

    @classmethod
    def get_available_abo_product_days(cls, production_day, customer):
        production_day_products = (
            cls.objects.published()
            .upcoming()
            .planned()
            .filter(product__is_recurring=True)
            .annotate(
                has_order=Exists(
                    Subquery(
                        CustomerOrderPosition.objects.filter(
                            Q(product=OuterRef("product"))
                            | Q(product__product_template=OuterRef("product")),
                            order__customer=customer,
                            order__production_day=OuterRef("production_day"),
                        )
                    )
                )
            )
            .exclude(
                production_day=production_day,
            )
            .filter(has_order=False)
            .distinct()
        )
        if customer and customer.user:
            production_day_products = production_day_products.available_to_user(
                customer.user
            )
        result = collections.defaultdict(dict)
        for production_day_product in production_day_products:
            production_days = result[production_day_product.product.pk]
            production_days[
                "{}".format(production_day_product.production_day.day_of_sale)
            ] = production_day_product.calculate_max_quantity()
        return result

    @property
    def has_picture(self):
        if self.product.image:
            return True
        return False

    @property
    def is_sold_out(self):
        return self.calculate_max_quantity() <= 0

    @property
    def is_locked(self):
        return self.production_plan and self.production_plan.is_locked

    def get_order_form(self, customer=None):
        from bakeup.shop.forms import CustomerOrderBatchForm

        quantity = 0
        if customer:
            existing_order = CustomerOrderPosition.objects.filter(
                product=self.product,
                order__customer=customer,
                order__production_day=self.production_day,
            )
            if existing_order:
                quantity = existing_order.first().quantity
        form = CustomerOrderBatchForm(
            initial={"product": self.product.pk, "quantity": quantity},
            prefix=f"production_day_{self.product.pk}",
            production_day_product=self,
            customer=customer,
        )
        return form

    @property
    def order_positions(self):
        return CustomerOrderPosition.objects.filter(
            Q(product=self.product) | Q(product__product_template=self.product),
            order__production_day=self.production_day,
        )

    def get_order_quantity(self):
        orders = CustomerOrderPosition.objects.filter(
            Q(product=self.product) | Q(product__product_template=self.product),
            order__production_day=self.production_day,
        )
        return orders.aggregate(quantity_sum=Sum("quantity"))["quantity_sum"] or 0

    def calculate_max_quantity(self, exclude_customer=None):
        orders = CustomerOrderPosition.objects.filter(
            Q(product=self.product) | Q(product__product_template=self.product),
            order__production_day=self.production_day,
        )
        if exclude_customer:
            orders = orders.exclude(order__customer=exclude_customer)
        ordered_quantity = (
            orders.aggregate(quantity_sum=Sum("quantity"))["quantity_sum"] or 0
        )
        max_orderable_quantity = max(self.max_quantity - ordered_quantity, 0)
        if self.product.max_order_qty and self.product.max_order_qty > 0:
            return min(max_orderable_quantity, self.product.max_order_qty)
        return max_orderable_quantity

    def calculate_max_quantity_for_customer(self, customer):
        # A customer keeps what they have ordered already, even when the
        # bakery has overbooked the product since.
        own_quantity = (
            CustomerOrderPosition.objects.filter(
                Q(product=self.product) | Q(product__product_template=self.product),
                order__production_day=self.production_day,
                order__customer=customer,
            ).aggregate(quantity_sum=Sum("quantity"))["quantity_sum"]
            or 0
        )
        return max(self.calculate_max_quantity(customer), own_quantity)

    def is_available_to_customer(self, customer):
        if not self.group:
            return True
        if self.group and self.group in customer.user.groups.all():
            return True
        return False


class PointOfSaleQuerySet(models.QuerySet):
    def selectable_by(self, customer=None, order=None):
        # Internal points of sale are assigned by the bakery. A customer only
        # gets one offered when it is already their own or their order's.
        own = [
            pk
            for pk in (
                customer and customer.point_of_sale_id,
                order and order.point_of_sale_id,
            )
            if pk
        ]
        return self.filter(Q(is_internal=False) | Q(pk__in=own))

    def public(self):
        return self.filter(is_internal=False)


class PointOfSale(CommonBaseClass):
    name = models.CharField(max_length=255, verbose_name=_("Name"))
    short_name = models.CharField(
        max_length=255, blank=True, null=True, verbose_name=_("Short Name")
    )
    is_primary = models.BooleanField(default=False, verbose_name=_("Primary?"))
    is_internal = models.BooleanField(
        default=False,
        verbose_name=_("Internal?"),
        help_text=_(
            "Internal points of sale can't be chosen by customers, neither when"
            " signing up nor when ordering. Only the bakery can assign them."
        ),
    )
    street = models.CharField(
        max_length=100, blank=True, null=True, verbose_name=_("Street")
    )
    street_number = models.CharField(
        max_length=10, blank=True, null=True, verbose_name=_("Street Number")
    )
    postal_code = models.CharField(
        max_length=10, blank=True, null=True, verbose_name=_("Postal Code")
    )
    city = models.CharField(
        max_length=100, blank=True, null=True, verbose_name=_("City")
    )
    description = models.TextField(blank=True, verbose_name=_("Description"))
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        blank=True,
        null=True,
        verbose_name=_("Latitude"),
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        blank=True,
        null=True,
        verbose_name=_("Longitude"),
    )

    objects = PointOfSaleQuerySet.as_manager()

    def __str__(self):
        return self.short_name or self.name

    def get_short_name(self):
        return self.short_name or self.name

    @property
    def address_lines(self):
        lines = [
            f"{self.street or ''} {self.street_number or ''}".strip(),
            f"{self.postal_code or ''} {self.city or ''}".strip(),
        ]
        return [line for line in lines if line]

    @property
    def address_line(self):
        return ", ".join(self.address_lines)

    @property
    def has_location(self):
        return self.latitude is not None and self.longitude is not None

    def pickup_times_for(self, production_day=None):
        """
        When customers can pick up here. With a production day only the times
        of its weekday, or all of them when none is on that weekday: the
        pick-up can also be on a later day.
        """
        if not self.pk:
            return []
        # In Python, so that prefetched pick-up times are used.
        pickup_times = list(self.pickup_times.all())
        if production_day:
            weekday = production_day.day_of_sale.weekday()
            on_weekday = [
                pickup_time
                for pickup_time in pickup_times
                if pickup_time.day_of_the_week == weekday
            ]
            return on_weekday or pickup_times
        return pickup_times

    def summary_for(self, production_day=None):
        """
        One line for the places where customers choose a point of sale: when
        and where to pick up. Empty without pick-up times and address.
        """
        parts = [
            str(pickup_time) for pickup_time in self.pickup_times_for(production_day)
        ]
        if self.address_line:
            parts.append(self.address_line)
        return " · ".join(parts)

    def get_customer_count(self):
        return self.customers.count()

    def get_orders_count(self):
        return CustomerOrder.objects.filter(point_of_sale=self).count()


class PointOfSalePickupTime(CommonBaseClass):
    point_of_sale = models.ForeignKey(
        "shop.PointOfSale", on_delete=models.CASCADE, related_name="pickup_times"
    )
    day_of_the_week = models.PositiveSmallIntegerField(
        choices=list(WEEKDAYS.items()), verbose_name=_("Weekday")
    )
    from_time = models.TimeField(verbose_name=_("From"))
    to_time = models.TimeField(verbose_name=_("Until"))

    class Meta:
        ordering = ("day_of_the_week", "from_time")

    def __str__(self):
        return "{}, {:%H:%M}–{:%H:%M} Uhr".format(
            self.get_day_of_the_week_display(), self.from_time, self.to_time
        )

    def clean(self):
        if self.from_time and self.to_time and self.to_time <= self.from_time:
            raise ValidationError(
                {"to_time": _("The pick-up has to end after it starts.")}
            )


class CustomerOrderPositionQuerySet(models.QuerySet):
    def produced(self):
        return self.filter(production_plan__state=ProductionPlan.State.PRODUCED)

    def of_products(self, products):
        """The positions of these products, also of the copies a started
        production plan made of them."""
        return self.filter(
            Q(product__in=products) | Q(product__product_template__in=products)
        )

    def _of_weeks(self, first_week, end):
        return self.filter(
            order__production_day__day_of_sale__gte=first_week,
            order__production_day__day_of_sale__lt=end,
        ).annotate(week=TruncWeek("order__production_day__day_of_sale"))

    def get_weekly_totals(self, first_week, end):
        """Revenue, pieces and orders per week of sale from first_week up to
        end, by the Monday of the week. Weeks without orders are missing."""
        return {
            row["week"]: row
            for row in self._of_weeks(first_week, end)
            .values("week")
            .annotate(
                revenue=Sum("price_total"),
                pieces=Sum("quantity"),
                orders=Count("order", distinct=True),
            )
            .order_by("week")
        }

    def get_week_products(self, first_week, end):
        """The products sold per week, most first, in one aggregation."""
        products = {}
        for row in (
            self._of_weeks(first_week, end)
            .annotate(
                name=Coalesce(
                    NullIf("product__display_name", Value("")), "product__name"
                ),
            )
            .values("week", "name")
            .annotate(quantity=Sum("quantity"))
            .order_by("week", "-quantity", "name")
        ):
            products.setdefault(row["week"], []).append(
                {"name": row["name"], "quantity": row["quantity"]}
            )
        return products


class BasePositionClass(CommonBaseClass):
    product = models.ForeignKey(
        "workshop.Product",
        on_delete=models.PROTECT,
        related_name="%(class)s_positions",
        verbose_name=_("Product"),
    )
    quantity = models.PositiveSmallIntegerField(verbose_name=_("Quantity"))
    comment = models.TextField(blank=True, null=True)

    class Meta:
        abstract = True


class CustomerOrderPosition(BasePositionClass):
    order = models.ForeignKey(
        "shop.CustomerOrder", on_delete=models.CASCADE, related_name="positions"
    )
    production_plan = models.ForeignKey(
        "workshop.ProductionPlan",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )
    is_paid = models.BooleanField(default=False)
    is_picked_up = models.BooleanField(default=False)
    is_locked = models.BooleanField(default=False)
    price = MoneyField(
        blank=True, null=True, max_digits=14, decimal_places=2, default_currency="EUR"
    )
    price_total = MoneyField(
        blank=True, null=True, max_digits=14, decimal_places=2, default_currency="EUR"
    )
    # the product's rate at the time of the order
    vat_rate = models.PositiveSmallIntegerField(
        choices=VatRate.choices, default=VatRate.REDUCED
    )

    objects = CustomerOrderPositionQuerySet.as_manager()

    class Meta:
        ordering = ["product"]

    def __str__(self):
        return "{}x {}".format(self.quantity, self.product)

    def save(self, *args, **kwargs):
        if self._state.adding:
            self.vat_rate = self.get_product().vat_rate
        if not self.price and self.get_product().sale_price:
            self.price = self.get_product().sale_price.price.amount
        if self.price and self.quantity:
            self.price_total = self.price * self.quantity
        super().save(*args, **kwargs)

    def get_product(self):
        if self.product.product_template:
            return self.product.product_template
        else:
            return self.product

    @property
    def has_started_production(self):
        """Its product is in production already: a change of the position
        no longer changes the production, see ProductionDay.started_product_ids."""
        return self.production_plan_id is not None and self.production_plan.is_locked


class CustomerQuerySet(models.QuerySet):
    def with_first_order_date(self):
        return self.annotate(
            first_order_date=Min("orders__production_day__day_of_sale")
        )


class Customer(CommonBaseClass):
    user = models.OneToOneField("users.User", on_delete=models.CASCADE)
    point_of_sale = models.ForeignKey(
        "shop.PointOfSale",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="customers",
        verbose_name=_("Point of Sale"),
    )
    street = models.CharField(
        max_length=100, blank=True, null=True, verbose_name=_("Street")
    )
    street_number = models.CharField(
        max_length=10, blank=True, null=True, verbose_name=_("Street Number")
    )
    postal_code = models.CharField(
        max_length=10, blank=True, null=True, verbose_name=_("Postal Code")
    )
    city = models.CharField(
        max_length=100, blank=True, null=True, verbose_name=_("City")
    )
    telephone_number = models.CharField(
        max_length=20, blank=True, null=True, verbose_name=_("Telephone Number")
    )

    objects = CustomerQuerySet.as_manager()

    class Meta:
        ordering = ("user__email",)

    def __str__(self):
        return "{}".format(self.user)

    @property
    def customer_number(self):
        return connection.tenant.clientsetting.customer_number_start + self.pk

    @property
    def total_ordered_positions(self):
        return CustomerOrderPosition.objects.filter(order__customer=self).count()

    @property
    def address_line(self):
        if not self.street and not self.street_number:
            return ""
        return f"{self.street or ''} {self.street_number or ''}"


class CustomerOrderQuerySet(models.QuerySet):
    def upcoming(self):
        today = timezone.now().date()
        return self.filter(production_day__day_of_sale__gte=today)

    def locked(self):
        return self.filter(
            Exists(
                Subquery(
                    CustomerOrderPosition.objects.filter(order=OuterRef("pk")).filter(
                        production_plan__state__gt=0
                    )
                )
            )
        )

    def planned(self):
        return self.filter(
            ~Exists(
                Subquery(
                    CustomerOrderPosition.objects.filter(order=OuterRef("pk")).filter(
                        production_plan__state__gt=0
                    )
                )
            )
        )

    def with_is_first_order(self):
        # The first order is the one on the customer's earliest production
        # day, no matter when it was placed or how many are already planned.
        earlier_orders = CustomerOrder.objects.filter(
            customer=OuterRef("customer"),
            production_day__day_of_sale__lt=OuterRef("production_day__day_of_sale"),
        )
        return self.annotate(
            is_first_order=Q(customer__isnull=False) & ~Exists(earlier_orders)
        )

    def for_delivery_bills(self):
        """The orders of a day as its orders list and its delivery bills show
        them, loaded at once: by the name of their point of sale, those without
        one last, then by customer."""
        return (
            self.with_is_first_order()
            .select_related("customer__user", "point_of_sale")
            .prefetch_related(
                "notes", "positions__product", "positions__production_plan"
            )
            .order_by(
                "point_of_sale__name",
                "point_of_sale",
                "customer__user__last_name",
                "pk",
            )
        )

    def for_order_list(self):
        """The orders of the list with what a row shows of them loaded at once:
        the day, the customer, the positions, the note and the sum."""
        price_total = (
            CustomerOrderPosition.objects.filter(order=OuterRef("pk"))
            .order_by()
            .values("order")
            .annotate(total=Sum("price_total"))
            .values("total")
        )
        return (
            self.with_is_first_order()
            .annotate(list_price_total=Subquery(price_total))
            .select_related("production_day", "customer__user", "point_of_sale")
            .prefetch_related("positions__product", "notes")
        )


class CustomerOrder(CommonBaseClass):
    # order_nr = models.CharField(max_length=255)
    production_day = models.ForeignKey(
        "shop.ProductionDay",
        on_delete=models.PROTECT,
        related_name="customer_orders",
        verbose_name=_("Production Day"),
    )
    customer = models.ForeignKey(
        "shop.Customer",
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name="orders",
        verbose_name=_("Customer"),
    )
    point_of_sale = models.ForeignKey(
        "shop.PointOfSale",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="customer_orders",
        verbose_name=_("Point of Sale"),
    )
    address = models.TextField()
    notes = GenericRelation(Note, related_query_name="notes")

    objects = CustomerOrderQuerySet.as_manager()

    class Meta:
        unique_together = ["production_day", "customer"]
        ordering = ["production_day", "-created"]

    def __str__(self):
        return "Customer order: {} {}".format(self.production_day, self.customer)

    def get_order_positions_string(self, html=False):
        separator = html and "<br>" or "\n"
        positions_string = ""
        for position in self.positions.all():
            price_total = ""
            if position.price_total:
                price_total = " {}".format(position.price_total)
            positions_string += (
                "{}x {}{}".format(
                    position.quantity, position.product.get_display_name(), price_total
                )
                + separator
            )
        return positions_string

    @property
    def price_total(self):
        # A list loads the positions of its orders at once.
        if "positions" in getattr(self, "_prefetched_objects_cache", {}):
            return sum(
                (
                    position.price_total.amount
                    for position in self.positions.all()
                    if position.price_total is not None
                ),
                Decimal(0),
            )
        return self.positions.aggregate(price_total=Sum("price_total", default=0))[
            "price_total"
        ]

    def get_selectable_point_of_sales(self):
        return self.production_day.point_of_sales.selectable_by(self.customer, self)

    @property
    def total_quantity(self):
        return self.positions.aggregate(total_quantity=Sum("quantity"))[
            "total_quantity"
        ]

    @property
    def is_picked_up(self):
        # A list loads the positions of its orders at once.
        if "positions" in getattr(self, "_prefetched_objects_cache", {}):
            return all(position.is_picked_up for position in self.positions.all())
        return not self.positions.filter(is_picked_up=False).exists()

    @property
    def is_locked(self):
        # Positions of products without a recipe have no plan and don't keep
        # the order open.
        return not self.positions.filter(
            Q(production_plan__state=0)
            | Q(production_plan__isnull=True, product__parents__isnull=False)
        ).exists()

    @property
    def order_nr(self):
        """
        Return an order number for a given basket
        """
        return connection.tenant.clientsetting.order_number_start + self.pk

    @property
    def has_abo(self):
        return self.positions.filter(
            customer_order_template_positions__isnull=False
        ).exists()

    def skip_abo(self, positions=None):
        """
        Remember that the customer does not want the abo order of these
        positions (default: all of the order) on this production day. Has to
        be called before the positions are deleted, see
        CustomerOrderTemplateSkip.
        """
        if not self.customer_id:
            return
        if positions is None:
            positions = self.positions.all()
        for position in positions:
            product = position.product.product_template or position.product
            # Asks the active abo and not the link of the position to it, so
            # positions ordered by hand are covered too.
            if (
                CustomerOrderTemplatePosition.objects.active()
                .filter(order_template__customer=self.customer, product=product)
                .exists()
            ):
                CustomerOrderTemplateSkip.objects.get_or_create(
                    customer=self.customer,
                    production_day=self.production_day,
                    product=product,
                )

    @classmethod
    def create_or_update_customer_order(
        cls, request, production_day, customer, products, point_of_sale=None
    ):
        with transaction.atomic():
            changes_detected = False
            point_of_sale = (
                point_of_sale
                and PointOfSale.objects.get(pk=point_of_sale)
                or customer.point_of_sale
            )
            old_customer_order = CustomerOrder.objects.filter(
                production_day=production_day, customer=customer
            ).first()
            customer_order, created = CustomerOrder.objects.update_or_create(
                production_day=production_day,
                customer=customer,
                defaults={
                    "point_of_sale": point_of_sale,
                },
            )
            if old_customer_order and old_customer_order.point_of_sale != point_of_sale:
                changes_detected = True
            for product, quantity in products.items():
                production_day_product = ProductionDayProduct.objects.get(
                    production_day=production_day, product=product
                )
                if not production_day_product.is_available_to_customer(customer):
                    messages.add_message(
                        request,
                        messages.INFO,
                        "Leider ist das Produkt {} nicht verfügbar.".format(
                            product.get_display_name()
                        ),
                    )
                    continue
                max_quantity = production_day_product.calculate_max_quantity(customer)
                old_position = CustomerOrderPosition.objects.filter(
                    Q(product=product) | Q(product__product_template=product),
                    order=customer_order,
                ).first()
                own_quantity = old_position.quantity if old_position else 0
                # The customer keeps or lowers what they have, even when the
                # product is overbooked; only more than that needs to be free.
                if (
                    quantity > own_quantity
                    and production_day_product.is_sold_out
                    and max_quantity <= own_quantity
                ):
                    messages.add_message(
                        request,
                        messages.INFO,
                        "Leider ist das Produkt {} schon ausverkauft und konnte nicht"
                        " mehr bestellt werden.".format(product.get_display_name()),
                    )
                    continue
                elif production_day_product.is_locked:
                    messages.add_message(
                        request,
                        messages.INFO,
                        "Das Produkt {} ist schon in Produktion und kann nicht mehr"
                        " bestellt werden.".format(product.get_display_name()),
                    )
                    continue
                if quantity > 0:
                    quantity = min(quantity, max(max_quantity, own_quantity))
                    price = None
                    price_total = None
                    if product.sale_price:
                        price = product.sale_price.price.amount
                        price_total = price * quantity
                    # Not `created`: that one says whether the order is new.
                    (
                        position,
                        position_created,
                    ) = CustomerOrderPosition.objects.filter(
                        Q(product=product) | Q(product__product_template=product)
                    ).update_or_create(
                        order=customer_order,
                        defaults={
                            "product": product,
                            "quantity": quantity,
                            "price": price,
                            "price_total": price_total,
                        },
                    )
                    if position_created:
                        changes_detected = True
                    elif old_position and old_position.quantity != quantity:
                        changes_detected = True
                elif quantity == 0:
                    positions = CustomerOrderPosition.objects.filter(
                        Q(product=product) | Q(product__product_template=product),
                        order=customer_order,
                    )
                    customer_order.skip_abo(list(positions))
                    deleted, object_types = positions.delete()
                    if deleted:
                        changes_detected = True

            return customer_order, created, changes_detected

    def get_production_day_products_ordered_list(self):
        production_day_products = (
            self.production_day.production_day_products.published().available_to_user(
                self.customer.user
            )
        )
        production_day_products = (
            production_day_products.annotate(
                ordered_quantity=Subquery(
                    self.positions.filter(
                        Q(product=OuterRef("product__pk"))
                        | Q(product__product_template=OuterRef("product__pk")),
                    ).values("quantity")
                )
            )
            .annotate(
                price=Subquery(
                    CustomerOrderPosition.objects.filter(
                        order__customer=self.customer,
                        order__production_day=self.production_day,
                        product=OuterRef("product__pk"),
                    ).values("price_total")
                )
            )
            .annotate(
                price=Subquery(
                    CustomerOrderPosition.objects.filter(
                        order__customer=self.customer,
                        order__production_day=self.production_day,
                        product=OuterRef("product__pk"),
                    ).values("price_total")
                )
            )
            .annotate(
                has_abo=Exists(
                    Subquery(
                        CustomerOrderTemplatePosition.objects.active().filter(
                            order_template__customer=self.customer,
                            product=OuterRef("product__pk"),
                        )
                    )
                )
            )
            .annotate(
                abo_qty=Subquery(
                    CustomerOrderTemplatePosition.objects.active()
                    .filter(
                        Q(orders__product=OuterRef("product__pk"))
                        | Q(orders__product__product_template=OuterRef("product__pk")),
                        orders__order__pk=self.pk,
                        orders__order__customer=self.customer,
                    )
                    .values("quantity")
                )
            )
        )
        return production_day_products

    def replace_message_tags(self, message, request):
        t = Template(message)
        client = request.tenant
        order_link = "{}{}#bestellung-{}".format(
            client.default_full_url,
            reverse_lazy("shop:order-list"),
            self.pk,
        )
        message = t.render(
            Context(
                {
                    "site_name": client.name,
                    "first_name": self.customer.user.first_name,
                    "last_name": self.customer.user.last_name,
                    "email": self.customer.user.email,
                    "order": SafeString(self.get_order_positions_string(html=True)),
                    "price_total": (
                        self.price_total and Money(self.price_total, "EUR") or ""
                    ),
                    "production_day": self.production_day.day_of_sale.strftime(
                        "%d.%m.%Y"
                    ),
                    "order_count": self.total_quantity,
                    "order_link_text": SafeString(
                        "<a href='{}'>{}</a>".format(order_link, "jetzt ändern")
                    ),
                    "order_link": order_link,
                    "point_of_sale": (
                        self.point_of_sale and self.point_of_sale.name or "-"
                    ),
                }
            )
        )
        return message

    def send_order_confirm_email(self, request):
        from bakeup.pages.models import BrandSettings, EmailSettings

        try:
            email_settings = EmailSettings.load(request_or_site=request)
            user_email = self.customer.user.email
            message_body = self.replace_message_tags(
                email_settings.email_order_confirm,
                request,
            )
            message_subject = self.replace_message_tags(
                email_settings.get_subject_with_prefix(
                    email_settings.email_order_confirm_subject
                ),
                request,
            )
            context = {
                "body": message_body,
                "brand_settings": BrandSettings.load(
                    request
                ),  # BrandSettings.load(request)
                "email_settings": email_settings,
                "contact": None,
                "absolute_url": request.tenant.default_full_url,
            }
            html = render_to_string(
                template_name="emails/system_email.html",
                context=context,
            )
            message = EmailMessage(
                message_subject,
                html,
                settings.DEFAULT_FROM_EMAIL,
                [user_email],
            )
            message.content_subtype = "html"
            if email_settings.email_order_confirm_attachment:
                # Opened for each mail: the settings and with them the file
                # are loaded once per request, and a file that was read to
                # its end attaches nothing to the next mail.
                with email_settings.email_order_confirm_attachment.file.open(
                    "rb"
                ) as attachment:
                    content = attachment.read()
                message.attach(
                    email_settings.email_order_confirm_attachment.title,
                    content,
                    "application/pdf",
                )
            message.send(fail_silently=False)
        except Exception:
            logger.exception("Sending order confirm email failed.", stack_info=True)

    def generate_order_cancellation_email(self, request):
        from bakeup.pages.models import BrandSettings, EmailSettings

        try:
            email_settings = EmailSettings.load(request_or_site=request)
            user_email = self.customer.user.email
            message_body = self.replace_message_tags(
                email_settings.email_order_cancellation,
                request,
            )
            context = {
                "body": message_body,
                "brand_settings": BrandSettings.load(
                    request
                ),  # BrandSettings.load(request)
                "email_settings": email_settings,
                "contact": None,
                "absolute_url": request.tenant.default_full_url,
            }
            html = render_to_string(
                template_name="emails/system_email.html",
                context=context,
            )
            message_subject = self.replace_message_tags(
                email_settings.get_subject_with_prefix(
                    email_settings.email_order_cancellation_subject
                ),
                request,
            )
            message = EmailMessage(
                message_subject,
                html,
                settings.DEFAULT_FROM_EMAIL,
                [user_email],
            )
            message.content_subtype = "html"
            return message
        except Exception:
            logger.exception(
                "Generating order cancellation email failed.", stack_info=True
            )


class CustomerOrderTemplatePositionQuerySet(models.QuerySet):
    def active(self):
        now = timezone.now()
        qs = self.filter(
            order_template__parent__isnull=True, order_template__start_date__lte=now
        )
        qs = qs.filter(
            Q(order_template__end_date__gte=now)
            | Q(order_template__end_date__isnull=True)
        )
        return qs


class CustomerOrderTemplatePosition(BasePositionClass):
    order_template = models.ForeignKey(
        "shop.CustomerOrderTemplate", on_delete=models.CASCADE, related_name="positions"
    )
    orders = models.ManyToManyField(
        "shop.CustomerOrderPosition", related_name="customer_order_template_positions"
    )

    objects = CustomerOrderTemplatePositionQuerySet.as_manager()

    def cancel(self):
        with transaction.atomic():
            template_order = self.order_template.prepare_update()
            template_order.positions.filter(product=self.product).delete()
            if not template_order.positions.exists():
                template_order.cancel()
            return template_order


class CustomerOrderTemplateQuerySet(models.QuerySet):
    def active(self):
        now = timezone.now()
        qs = self.filter(parent__isnull=True, start_date__lte=now)
        qs = qs.filter(Q(end_date__gte=now) | Q(end_date__isnull=True))
        return qs


class CustomerOrderTemplate(CommonBaseClass):
    parent = models.OneToOneField(
        "self", blank=True, null=True, related_name="child", on_delete=models.SET_NULL
    )
    customer = models.ForeignKey(
        "shop.Customer", on_delete=models.PROTECT, related_name="order_templates"
    )
    start_date = models.DateTimeField(blank=True, null=True)
    end_date = models.DateTimeField(blank=True, null=True)
    is_locked = models.BooleanField(default=False)

    objects = CustomerOrderTemplateQuerySet.as_manager()

    def __str__(self):
        return "Customer abo: #{}".format(self.pk)

    @property
    def is_running(self):
        if self.start_date <= timezone.now():
            if not self.end_date or self.end_date >= timezone.now():
                return True
        return False

    def get_state(self):
        if self.is_running:
            return _("running")
        return _("finished")

    def set_locked(self):
        if not self.is_locked:
            self.is_locked = True
            self.save(update_fields=["is_locked", "updated"])

    def cancel(self):
        self.end_date = timezone.now()
        self.save(update_fields=["end_date", "updated"])

    def prepare_update(self):
        if self.is_locked or not self.is_running:
            self.end_date = timezone.now()
            order_template = CustomerOrderTemplate.objects.create(
                customer=self.customer, start_date=timezone.now(), is_locked=False
            )
            for position in self.positions.all():
                CustomerOrderTemplatePosition.objects.create(
                    order_template=order_template,
                    product=position.product,
                    quantity=position.quantity,
                )
            self.parent = order_template
            self.save()
            return order_template
        else:
            return self

    @classmethod
    def create_abo_orders_for_production_days(
        cls, customer, customer_order_template_positions, production_days, request
    ):
        """
        Create the missing abo orders of the customer on the production days
        and return the created positions. Days and products the customer
        opted out of (CustomerOrderTemplateSkip) are left alone.
        """
        # TODO its a bit ugly to loop the request object till here. maybe this should go somewhere else
        created_positions = []
        with transaction.atomic():
            # TODO check if its ok without .exclude(production_day=production_day)
            for production_day in production_days:
                is_order_created = False
                customer_order = None
                for (
                    customer_order_template_position
                ) in customer_order_template_positions:
                    product = customer_order_template_position.product
                    if CustomerOrderTemplateSkip.objects.filter(
                        customer=customer,
                        production_day=production_day,
                        product=product,
                    ).exists():
                        continue
                    customer_order_position = CustomerOrderPosition.objects.filter(
                        Q(product=product) | Q(product__product_template=product),
                        order__production_day=production_day,
                        order__customer=customer,
                    )
                    production_day_product = (
                        production_day.production_day_products.published().filter(
                            product=product
                        )
                    )
                    if not customer_order_position.exists() and production_day_product:
                        if (
                            not production_day.point_of_sales.exists()
                            or customer.point_of_sale
                            in production_day.point_of_sales.all()
                        ):
                            # check if pos is available for this production day
                            production_day_product = production_day_product.get()
                            max_quantity = (
                                production_day_product.calculate_max_quantity(customer)
                            )
                            quantity = min(
                                customer_order_template_position.quantity, max_quantity
                            )
                            if not production_day_product.is_locked and quantity > 0:
                                print(
                                    "Create Abo order: ",
                                    production_day,
                                    product,
                                    quantity,
                                )
                                customer_order, created = (
                                    CustomerOrder.objects.get_or_create(
                                        production_day=production_day,
                                        customer=customer,
                                        defaults={
                                            "point_of_sale": customer.point_of_sale,
                                        },
                                    )
                                )
                                price = None
                                price_total = None
                                if product.sale_price:
                                    price = product.sale_price.price.amount
                                    price_total = price * quantity
                                position = CustomerOrderPosition.objects.create(
                                    order=customer_order,
                                    product=product,
                                    quantity=quantity,
                                    price=price,
                                    price_total=price_total,
                                )
                                customer_order_template_position.orders.add(position)
                                customer_order_template_position.order_template.set_locked()
                                created_positions.append(position)
                                is_order_created = True
                from bakeup.pages.models import EmailSettings

                if (
                    is_order_created
                    and EmailSettings.load(
                        request_or_site=request
                    ).send_email_order_confirm
                ):
                    # Sent once the orders are committed, a request that
                    # fails must not have confirmed them.
                    transaction.on_commit(
                        partial(customer_order.send_order_confirm_email, request)
                    )
        return created_positions

    @classmethod
    def create_customer_order_template(
        cls,
        request,
        customer,
        products,
        production_day=None,
        create_future_production_day_orders=False,
    ):
        order_template, created = CustomerOrderTemplate.objects.get_or_create(
            parent=None,
            customer=customer,
            defaults={
                "start_date": timezone.now(),
            },
        )
        # raise Exception('here')
        customer_order_template_positions = []
        if products:
            order_template = order_template.prepare_update()
        for product, quantity in products.items():
            exisitng_position = CustomerOrderTemplatePosition.objects.filter(
                order_template=order_template,
                product=product,
            )
            if quantity == 0 and exisitng_position.exists():
                CustomerOrderTemplatePosition.objects.filter(
                    order_template=order_template,
                    product=product,
                ).first().cancel()
                continue
            if product.is_open_for_abo and quantity > 0:
                existing_abo_qty = 0
                if exisitng_position.exists():
                    existing_abo_qty = exisitng_position.first().quantity
                if product.available_abo_quantity and quantity > (
                    product.available_abo_quantity + existing_abo_qty
                ):
                    quantity = product.available_abo_quantity
                    messages.add_message(
                        request,
                        messages.INFO,
                        "Es sind nicht mehr genügend Abo Plätze verfügbar. Es wurde"
                        f" eine kleinere Menge von {product.name} abonniert.",
                    )
                (
                    order_template_position,
                    created,
                ) = CustomerOrderTemplatePosition.objects.update_or_create(
                    order_template=order_template,
                    product=product,
                    defaults={
                        "quantity": quantity,
                    },
                )
                customer_order_template_positions.append(order_template_position)
        if create_future_production_day_orders and customer_order_template_positions:
            # create orders for all planned future production days
            production_days = (
                ProductionDay.objects.published()
                .upcoming()
                .planned()
                .filter(
                    production_day_products__product__in=[
                        position.product.pk
                        for position in customer_order_template_positions
                    ]
                )
                .distinct()
            )
            CustomerOrderTemplate.create_abo_orders_for_production_days(
                customer, customer_order_template_positions, production_days, request
            )

        return order_template


class CustomerOrderTemplateSkip(CommonBaseClass):
    """
    The customer does not want the abo order of this product on this
    production day. Written whenever an abo position is removed, because a
    removed order is deleted and would otherwise look like one that was never
    created. Points at the production day and not at its date, so it stays
    valid when the day is moved.
    """

    customer = models.ForeignKey(
        "shop.Customer",
        on_delete=models.CASCADE,
        related_name="order_template_skips",
        verbose_name=_("Customer"),
    )
    production_day = models.ForeignKey(
        "shop.ProductionDay",
        on_delete=models.CASCADE,
        related_name="order_template_skips",
        verbose_name=_("Production Day"),
    )
    product = models.ForeignKey(
        "workshop.Product",
        on_delete=models.CASCADE,
        related_name="order_template_skips",
        verbose_name=_("Product"),
    )

    class Meta:
        verbose_name = _("Skipped abo order")
        verbose_name_plural = _("Skipped abo orders")
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "production_day", "product"],
                name="unique_order_template_skip",
            )
        ]

    def __str__(self):
        return "Skipped abo order: {} {} {}".format(
            self.production_day, self.customer, self.product
        )


# class ProductionDay
