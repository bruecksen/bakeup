import random
from datetime import date, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from bakeup.shop.models import (
    Customer,
    CustomerOrder,
    CustomerOrderPosition,
    PointOfSale,
    ProductionDay,
    ProductionDayProduct,
)
from bakeup.workshop.models import Product, ProductionPlan


class Command(BaseCommand):
    # Runs in the schema of one tenant:
    # manage.py tenant_command create_example_days --schema=<tenant>
    #
    # Example data for trying things out on a development or staging
    # instance: a production day on every Wednesday and Saturday of the coming
    # weeks, with products, orders of the customers there are and the
    # production plans. It uses the products, customers and points of sale of
    # the tenant and creates none of them.
    #
    # Three things keep it from writing where it shouldn't:
    # - It refuses to run unless settings.EXAMPLE_DATA_ALLOWED is on
    #   (DJANGO_EXAMPLE_DATA_ALLOWED in the environment), which production
    #   doesn't set.
    # - Without --execute nothing is kept: the days are created in a
    #   transaction that is rolled back.
    # - It only adds days: a date that has a production day is skipped, and
    #   nothing that exists is changed or deleted. Orders are created
    #   directly, no email is sent.
    help = "Creates example production days with orders (not on production)"

    WEEKDAYS = (2, 5)

    def add_arguments(self, parser):
        parser.add_argument(
            "--start",
            type=date.fromisoformat,
            help="First day (YYYY-MM-DD), default is today",
        )
        parser.add_argument(
            "--weeks",
            type=int,
            default=6,
            help="Number of weeks to fill, default 6",
        )
        parser.add_argument(
            "--execute",
            action="store_true",
            help="Create the days, the default only lists them",
        )

    def handle(self, *args, **options):
        tenant = connection.tenant
        if not settings.EXAMPLE_DATA_ALLOWED:
            raise CommandError(
                "Example data is not allowed here. Set"
                " DJANGO_EXAMPLE_DATA_ALLOWED=True in the environment of a"
                " development or staging instance, never on production."
            )
        if connection.schema_name == "public":
            raise CommandError(
                "Run it for one tenant: manage.py tenant_command"
                " create_example_days --schema=<tenant>"
            )
        if not 1 <= options["weeks"] <= 26:
            raise CommandError("--weeks must be between 1 and 26")

        products = list(
            Product.objects.filter(is_sellable=True, product_template__isnull=True)
        )
        with_recipe = [product for product in products if product.parents.exists()]
        without_recipe = [
            product for product in products if not product.parents.exists()
        ]
        customers = list(Customer.objects.filter(user__is_active=True)[:40])
        points_of_sale = list(PointOfSale.objects.filter(is_internal=False))
        missing = [
            label
            for label, found in [
                ("sellable products with a recipe", len(with_recipe) >= 3),
                ("active customers", customers),
                ("points of sale", points_of_sale),
            ]
            if not found
        ]
        if missing:
            raise CommandError(
                f"The tenant {tenant.schema_name} lacks {', '.join(missing)}."
                " Create them first, the command only adds days and orders."
            )

        start = options["start"] or timezone.localdate()
        count = 0
        with transaction.atomic():
            for offset in range(options["weeks"] * 7):
                day = start + timedelta(days=offset)
                if day.weekday() not in self.WEEKDAYS:
                    continue
                if ProductionDay.objects.filter(day_of_sale=day).exists():
                    self.stdout.write(f"{day}  exists, skipped")
                    continue
                chosen, orders = self.create_day(
                    day, offset, with_recipe, without_recipe, customers, points_of_sale
                )
                self.stdout.write(f"{day}  {chosen} products, {orders} orders")
                count += 1
            if not options["execute"]:
                transaction.set_rollback(True)

        if options["execute"]:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Created {count} production days in {tenant.schema_name}"
                )
            )
        else:
            self.stdout.write(
                f"Would create {count} production days in {tenant.schema_name},"
                " nothing was kept. Run again with --execute."
            )

    def create_day(
        self, day, offset, with_recipe, without_recipe, customers, points_of_sale
    ):
        production_day = ProductionDay.objects.create(day_of_sale=day)
        production_day.point_of_sales.set(points_of_sale)
        chosen = random.sample(with_recipe, random.randint(3, min(6, len(with_recipe))))
        if without_recipe and random.random() < 0.5:
            chosen.append(random.choice(without_recipe))
        for product in chosen:
            ProductionDayProduct.objects.create(
                production_day=production_day,
                product=product,
                max_quantity=random.choice([8, 10, 12, 15, 20, 30]),
                is_published=random.random() < 0.85,
            )
        # Days further away have fewer orders yet.
        orders = min(max(0, random.randint(4, 22) - offset // 3), len(customers))
        for customer in random.sample(customers, orders):
            order = CustomerOrder.objects.create(
                production_day=production_day,
                customer=customer,
                point_of_sale=customer.point_of_sale or random.choice(points_of_sale),
                address="",
            )
            for product in random.sample(
                chosen, random.randint(1, min(3, len(chosen)))
            ):
                CustomerOrderPosition.objects.create(
                    order=order, product=product, quantity=random.randint(1, 3)
                )
        production_day.create_or_update_production_plans(
            state=ProductionPlan.State.PLANNED, create_max_quantity=True
        )
        # The positions belong to the plan of their product, as when a plan is
        # created from the production day.
        for day_product in production_day.production_day_products.all():
            if day_product.production_plan_id:
                CustomerOrderPosition.objects.filter(
                    order__production_day=production_day, product=day_product.product
                ).update(production_plan=day_product.production_plan)
        return len(chosen), orders
