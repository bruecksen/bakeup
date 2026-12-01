from types import SimpleNamespace

from django.db import models
from django.db.models import F
from django.utils.translation import gettext

from bakeup.core.models import AbstractBaseManager


class ProductManager(AbstractBaseManager):
    def get_queryset(self):
        return super().get_queryset().filter(product_template__isnull=True)

    def templates(self, *args, **kwargs):
        return (
            super().get_queryset(*args, **kwargs).filter(product_template__isnull=False)
        )


class ProductHierarchyManager(AbstractBaseManager):
    def with_weights(self):
        return self.annotate(
            calculated_weight=F("quantity") * F("child__weight")
        ).order_by("-calculated_weight")


class ProductionDayProductManager(AbstractBaseManager):
    def get_queryset(self):
        return super().get_queryset().filter(product_template__isnull=False)


class ReminderMessageManager(AbstractBaseManager):
    """The pickup emails of a production day, see ReminderMessage."""

    def build_default(self, request, production_day):
        """A new email: the text from the email settings."""
        from bakeup.pages.models import EmailSettings

        email_settings = EmailSettings.load(request_or_site=request)
        return self.model(
            production_day=production_day,
            subject=email_settings.get_subject_with_prefix(
                email_settings.production_day_reminder_subject
            ),
            body=email_settings.production_day_reminder_body,
        )

    def of_day(self, production_day):
        """Every email of the day with what its row in the list shows."""
        return (
            self.filter(production_day=production_day)
            .select_related("point_of_sale", "production_day")
            .prefetch_related("points_of_sale")
        )

    def get_mail_orders(self, mails, orders):
        """The ids of the orders each mail goes to, by mail id. A mail from
        before mails kept their orders goes by its point of sale: to the orders
        of that point, or to all without one."""
        kept = {}
        for mail_id, order_id in self.model.orders.through.objects.filter(
            remindermessage__in=[mail.pk for mail in mails]
        ).values_list("remindermessage_id", "customerorder_id"):
            kept.setdefault(mail_id, set()).add(order_id)
        return {
            mail.pk: kept.get(mail.pk)
            or {
                order.pk
                for order in orders
                if mail.point_of_sale_id in (None, order.point_of_sale_id)
            }
            for mail in mails
        }

    def get_notified(self, production_day, orders, exclude=None):
        """The ids of the orders a queued, sending or sent email has."""
        mails = self.filter(
            production_day=production_day, state__in=self.model.MAIL_STATES
        )
        if exclude is not None and exclude.pk:
            mails = mails.exclude(pk=exclude.pk)
        mails = list(mails.only("pk", "point_of_sale_id"))
        return (
            set().union(*self.get_mail_orders(mails, orders).values())
            if mails
            else set()
        )

    def failed_since(self, day):
        """The emails of the days from day on that didn't reach someone."""
        return (
            self.filter(production_day__day_of_sale__gte=day)
            .exclude(error_log={})
            .select_related("production_day")
            .order_by("production_day__day_of_sale", "pk")
        )

    def get_badge(self, production_day, order_ids):
        """How far the pickup emails of a day got, for the next day on the
        dashboard: nothing while nothing is sent, a check when a mail went to
        every order, "12 / 14" when to some. Two small queries, order_ids are
        the orders of the day with their point of sale."""
        mails = list(
            self.filter(
                production_day=production_day, state__in=self.model.MAIL_STATES
            ).only("point_of_sale_id")
        )
        if not mails:
            return None
        # An order as get_mail_orders needs it.
        orders = [
            SimpleNamespace(pk=pk, point_of_sale_id=point_of_sale)
            for pk, point_of_sale in order_ids
        ]
        covered = set().union(*self.get_mail_orders(mails, orders).values())
        reached = sum(order.pk in covered for order in orders)
        if reached == len(orders):
            return "✓"
        return gettext("%(notified)s / %(points)s") % {
            "notified": reached,
            "points": len(orders),
        }


class DismissedTodoManager(models.Manager):
    def dismiss(self, key, user):
        """Ticks a hint of the dashboard off for the whole bakery."""
        self.get_or_create(key=key, defaults={"user": user})

    def exclude_dismissed(self, todos):
        """The things to do without those ticked off."""
        dismissed = set(
            self.filter(key__in=[todo["key"] for todo in todos]).values_list(
                "key", flat=True
            )
        )
        return [todo for todo in todos if todo["key"] not in dismissed]

    def delete_before(self, when):
        self.filter(created__lt=when).delete()


class TaskManager(models.Manager):
    def get_open(self):
        """The open tasks written on the dashboard, oldest first, each with who
        wrote it: the first name, else the username."""
        tasks = list(self.filter(done_at__isnull=True).select_related("created_by"))
        for task in tasks:
            user = task.created_by
            task.author = (user.first_name or user.username) if user else ""
            task.key = f"task:{task.pk}"
        return tasks

    def delete_done_before(self, when):
        self.filter(done_at__lt=when).delete()
