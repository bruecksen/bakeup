from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.test import RequestFactory
from django.utils import timezone

from bakeup.core.tenant_settings import TenantSettings
from bakeup.pages.models import EmailSettings
from bakeup.shop.models import ProductionDay


class Command(BaseCommand):
    # Runs in the schema of one tenant:
    # manage.py tenant_command create_missing_abo_orders --schema=<tenant>
    #
    # Runs the same abo run as publishing a product in the production day
    # form, for every published product of the days. Orders that exist are
    # left alone, whatever their quantity, and so is everything a customer
    # opted out of (CustomerOrderTemplateSkip). Without --execute nothing is
    # kept: the run happens in a transaction that is rolled back.
    help = "Creates the abo orders that are missing on published production days"

    def add_arguments(self, parser):
        parser.add_argument(
            "--day",
            type=date.fromisoformat,
            help="Day of sale (YYYY-MM-DD), default are all days from today on",
        )
        parser.add_argument(
            "--execute",
            action="store_true",
            help="Create the orders, the default only lists them",
        )
        parser.add_argument(
            "--no-mail",
            action="store_true",
            help="Do not send the order confirmations of the created orders",
        )

    def handle(self, *args, **options):
        tenant = connection.tenant
        if options["day"]:
            production_days = ProductionDay.objects.filter(day_of_sale=options["day"])
            if not production_days.exists():
                raise CommandError(f"No production day on {options['day']}")
        else:
            production_days = ProductionDay.objects.filter(
                day_of_sale__gte=timezone.now().date()
            )
        TenantSettings.overload_settings(tenant)
        # The abo run reads the tenant and its settings from the request.
        request = RequestFactory().get("/")
        request.tenant = tenant
        email_settings = EmailSettings.load(request_or_site=request)
        if options["no_mail"]:
            # Only on the copy the request caches, it is not saved.
            email_settings.send_email_order_confirm = False
        sends_mail = options["execute"] and email_settings.send_email_order_confirm

        count = 0
        with transaction.atomic():
            for production_day in production_days.order_by("day_of_sale"):
                positions = production_day.create_template_orders(request)
                for position in sorted(
                    positions,
                    key=lambda position: (
                        str(position.order.customer),
                        position.product.name,
                    ),
                ):
                    self.stdout.write(
                        f"{production_day.day_of_sale}  {position.order.customer}"
                        f"  {position.quantity} x {position.product.name}"
                    )
                count += len(positions)
            if not options["execute"]:
                transaction.set_rollback(True)

        if options["execute"]:
            self.stdout.write(
                self.style.SUCCESS(
                    f"{count} abo order positions created, confirmations "
                    f"{'sent' if sends_mail else 'not sent'}."
                )
            )
        else:
            self.stdout.write(
                f"{count} abo order positions are missing. Nothing was created, "
                "run again with --execute."
            )
