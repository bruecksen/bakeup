from django import forms
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.forms import (
    BaseFormSet,
    BaseModelFormSet,
    formset_factory,
    modelformset_factory,
)
from django.utils.translation import gettext_lazy as _

from bakeup.shop.models import (
    Customer,
    CustomerOrderPosition,
    PointOfSale,
    ProductionDay,
    ProductionDayProduct,
)
from bakeup.workshop.models import Product


class CustomerOrderForm(forms.Form):
    quantity = forms.IntegerField(label=_("Quantity"))

    def __init__(self, *args, **kwargs):
        self.production_day_product = kwargs.pop("production_day_product")
        self.product = self.production_day_product.product
        self.customer = kwargs.pop("customer", None)
        super().__init__(*args, **kwargs)
        if (
            self.production_day_product.production_plan
            and self.production_day_product.production_plan.is_locked
        ):
            self.fields["quantity"].disabled = True
        self.fields["quantity"].widget.attrs.update(
            {
                "min": 0,
                "max": self.production_day_product.calculate_max_quantity(
                    self.customer
                ),
            }
        )

    def clean(self):
        cleaned_data = self.cleaned_data
        if int(
            cleaned_data["quantity"]
        ) > self.production_day_product.calculate_max_quantity(self.customer):
            raise forms.ValidationError(_("Sorry, but we don't have enough products."))
        if self.production_day_product.is_locked:
            raise forms.ValidationError(
                _("Sorry, but this production day is already locked.")
            )

        return cleaned_data


class CustomerOrderBatchForm(forms.Form):
    product = forms.CharField(widget=forms.HiddenInput)
    quantity = forms.IntegerField(label=_("Quantity"))

    def __init__(self, *args, **kwargs):
        production_day_product = kwargs.pop("production_day_product")
        kwargs.pop("customer")
        super().__init__(*args, **kwargs)
        if (
            production_day_product.production_plan
            and production_day_product.production_plan.is_locked
        ):
            self.fields["product"].disabled = True
            self.fields["quantity"].disabled = True
        self.fields["quantity"].widget.attrs.update(
            {"min": 0, "max": production_day_product.calculate_max_quantity()}
        )


class CustomerProductionDayOrderForm(forms.Form):
    product_quantity = None
    next_url = forms.CharField(widget=forms.HiddenInput(), required=False)

    def __init__(self, *args, **kwargs):
        self.production_day_products = kwargs.pop("production_day_products", None)
        self.customer = kwargs.pop("customer", None)
        super().__init__(*args, **kwargs)
        for production_day_product in self.production_day_products:
            if (
                not production_day_product.is_locked
                and not production_day_product.is_sold_out
            ):
                self.fields[
                    f"production_day_{production_day_product.product.pk}-product"
                ] = forms.IntegerField(widget=forms.HiddenInput, required=False)
                self.fields[
                    f"production_day_{production_day_product.product.pk}-quantity"
                ] = forms.IntegerField(label=_("Quantity"), required=False)

    def clean(self):
        cleaned_data = self.cleaned_data
        self.product_quantity = {}
        for production_day_product in self.production_day_products:
            if cleaned_data.get(
                f"production_day_{production_day_product.product.pk}-product"
            ):
                product = cleaned_data[
                    f"production_day_{production_day_product.product.pk}-product"
                ]
                quantity = cleaned_data[
                    f"production_day_{production_day_product.product.pk}-quantity"
                ]
                if not product == production_day_product.product.pk:
                    raise forms.ValidationError(_("Wrong product"))
                if quantity > production_day_product.calculate_max_quantity(
                    self.customer
                ):
                    raise forms.ValidationError(
                        _("Sorry, but we don't have enough products.")
                    )
                self.product_quantity[production_day_product.product] = quantity
        return cleaned_data


class ProductionDayForm(forms.ModelForm):
    class Meta:
        model = ProductionDay
        fields = ["day_of_sale", "description", "point_of_sales"]
        widgets = {
            # A text field with the calendar of the workshop, which shows
            # the days that exist (initDayPickers in project.js).
            "day_of_sale": forms.DateInput(
                format="%d.%m.%Y",
                attrs={
                    "class": "form-control",
                    "placeholder": _("Select a date"),
                    "autocomplete": "off",
                    "data-day-picker": "block",
                    "data-day-picker-days": "taken-days",
                },
            ),
            "description": forms.Textarea(attrs={"rows": 3}),
            "point_of_sales": forms.CheckboxSelectMultiple(
                attrs={"class": "form-control"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not PointOfSale.objects.exists():
            del self.fields["point_of_sales"]
        elif not self.instance.pk:
            self.fields["point_of_sales"].initial = PointOfSale.objects.all()


class ProductionDayProductForm(forms.ModelForm):
    class Meta:
        model = ProductionDayProduct
        fields = ["product", "max_quantity", "is_published"]


class CustomerOrderPositionForm(forms.ModelForm):
    # A position of a product whose production is started is changed only
    # with this ticked, the production stays as it is.
    confirm_change = forms.BooleanField(required=False, label=_("Change anyway"))

    class Meta:
        model = CustomerOrderPosition
        fields = ["product", "quantity"]

    def __init__(self, *args, **kwargs):
        self.production_day_products = kwargs.pop(
            "production_day_products", Product.objects.all()
        )
        self.production_day = kwargs.pop("production_day", None)
        if "instance" in kwargs:
            initial = kwargs.get("initial", {})
            initial["product"] = kwargs["instance"].get_product()
            kwargs["initial"] = initial
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = self.production_day_products
        self.fields["confirm_change"].widget.attrs.update(
            {"class": "form-check-input", "data-confirm-change": ""}
        )
        # The plan of a new row is known once its product is cleaned.
        self._started_plan = None
        if self.instance.pk and self.instance.has_started_production:
            self._started_plan = self.instance.production_plan
            # The product of a started position stays, only its quantity
            # can be changed and only with the consent.
            self.fields["product"].disabled = True
            if not self["confirm_change"].value():
                self.fields["quantity"].widget.attrs["readonly"] = True

    @property
    def started_plan(self):
        """The started production plan of the product of this row, None for
        a product still to be planned."""
        if self.is_bound and self._started_plan is None:
            # Cleaning finds the plan of a newly chosen product.
            self.errors
        return self._started_plan

    @property
    def ordered_quantity(self):
        return self.production_day.get_ordered_quantity(
            self.started_plan.product.product_template
        )

    @property
    def is_confirmed(self):
        return bool(self["confirm_change"].value())

    @property
    def changes_started_production(self):
        """A new position or a new quantity of a started product."""
        return bool(self.started_plan) and (
            self.instance.pk is None
            or bool({"product", "quantity"} & set(self.changed_data))
        )

    def get_started_production_error(self):
        return ValidationError(
            _(
                "The production of %(product)s is already running. Confirm"
                " “Change anyway” to change the order nonetheless."
            ),
            code="started_production",
            params={"product": self.started_plan.product.get_display_name()},
        )

    def clean(self):
        cleaned_data = super().clean()
        product = cleaned_data.get("product")
        if self._started_plan is None and product and self.production_day:
            self._started_plan = self.production_day.get_started_production_plan(
                product
            )
        if self.changes_started_production and not cleaned_data.get("confirm_change"):
            raise self.get_started_production_error()
        return cleaned_data


class BaseCustomerOrderPositionFormSet(BaseModelFormSet):
    def clean(self):
        """Removing a position of a started product needs the consent too.
        A formset doesn't validate the rows marked for deletion, so it is
        checked here."""
        super().clean()
        unconfirmed = [
            form
            for form in self.deleted_forms
            if form.instance.pk and form.started_plan and not form.is_confirmed
        ]
        for form in unconfirmed:
            if not form.has_error(NON_FIELD_ERRORS, "started_production"):
                form.add_error(None, form.get_started_production_error())
        if unconfirmed:
            raise ValidationError(
                [form.get_started_production_error() for form in unconfirmed]
            )

    def get_changed_started_plans(self):
        """The started plans whose orders this save changes: new, changed
        and removed positions of started products."""
        plans = {}
        for form in self.forms:
            if not form.started_plan:
                continue
            if (form in self.deleted_forms and form.instance.pk) or (
                form not in self.deleted_forms and form.changes_started_production
            ):
                plans[form.started_plan.pk] = form.started_plan
        return list(plans.values())


class BaseBatchCustomerOrderFormFormSet(BaseFormSet):
    def clean(self):
        """Checks that orders don't exceed max or quantity in production"""
        if any(self.errors):
            # Don't bother validating the formset unless each form is valid on its own
            return
        if self.forms:
            production_day = self.forms[0].production_day
            products_qty = {}
            for product in production_day.production_day_products.all():
                products_qty["product_{}".format(product.product.pk)] = {
                    "max_qty": product.max_quantity,
                    "ordered_qty": 0,
                    "is_locked": (
                        product.production_plan and product.production_plan.is_locked
                    ),
                }
            for form in self.forms:
                for product in products_qty.keys():
                    ordered_qty = form.cleaned_data.get(product)
                    if ordered_qty:
                        products_qty[product]["ordered_qty"] = (
                            products_qty[product]["ordered_qty"] + ordered_qty
                        )
            if any(
                v["is_locked"] and v["ordered_qty"] > v["max_qty"]
                for k, v in products_qty.items()
            ):
                raise ValidationError(
                    _("There are more products ordered then max qty.")
                )


class BatchCustomerOrderForm(forms.Form):
    customer = forms.CharField(widget=forms.HiddenInput)
    customer_name = forms.CharField(disabled=True, required=False)

    def __init__(self, *args, **kwargs):
        self.production_day = kwargs.pop("production_day")
        super().__init__(*args, **kwargs)
        # self.fields['customer'].widget.attrs['disabled'] = True
        # self.fields['customer'].label_from_instance = lambda instance: "{} ({})".format(instance, instance.user.email)
        started_product_ids = self.production_day.started_product_ids
        for product in self.production_day.production_day_products.all():
            field_name = "product_{}".format(product.product.pk)
            self.fields[field_name] = forms.IntegerField(
                required=False,
                label=_("{} (max. {})").format(
                    product.product.name, product.max_quantity
                ),
                widget=forms.NumberInput(attrs={"placeholder": _("Quantity")}),
                # Started products are changed only in the form of an order,
                # with the consent there.
                disabled=product.product.pk in started_product_ids,
            )

    def get_product_fields(self):
        for field_name in self.fields:
            if field_name.startswith("product_"):
                yield self[field_name]


class BaseProductionDayProductFormSet(BaseModelFormSet):
    def clean(self):
        """Checks that no two articles have the same title."""
        if any(self.errors):
            # Don't bother validating the formset unless each form is valid on its own
            return

        products = []
        for form in self.forms:
            if self.can_delete and self._should_delete_form(form):
                continue
            product = form.cleaned_data.get("product")
            if product in products:
                raise ValidationError(_("You can't add the same product twice!"))
            products.append(product)


ProductionDayProductFormSet = modelformset_factory(
    ProductionDayProduct,
    fields=("product", "max_quantity", "is_published", "group"),
    extra=1,
    can_delete=True,
    formset=BaseProductionDayProductFormSet,
)

CustomerOrderPositionFormSet = modelformset_factory(
    CustomerOrderPosition,
    form=CustomerOrderPositionForm,
    formset=BaseCustomerOrderPositionFormSet,
    extra=0,
    can_delete=True,
)

BatchCustomerOrderFormSet = formset_factory(
    form=BatchCustomerOrderForm,
    extra=0,
    formset=BaseBatchCustomerOrderFormFormSet,
)


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["point_of_sale"]


class BatchCustomerOrderTemplateForm(forms.Form):
    customer = forms.CharField(widget=forms.HiddenInput)
    customer_name = forms.CharField(disabled=True, required=False)

    def __init__(self, *args, **kwargs):
        self.products = Product.objects.filter(is_recurring=True)
        super().__init__(*args, **kwargs)
        # self.fields['customer'].widget.attrs['disabled'] = True
        # self.fields['customer'].label_from_instance = lambda instance: "{} ({})".format(instance, instance.user.email)
        for product in self.products:
            field_name = "product_{}".format(product.pk)
            self.fields[field_name] = forms.IntegerField(
                required=False,
                label=product.name,
                widget=forms.NumberInput(attrs={"placeholder": _("Quantity")}),
            )

    def get_product_fields(self):
        for field_name in self.fields:
            if field_name.startswith("product_"):
                yield self[field_name]


BatchCustomerOrderTemplateFormSet = formset_factory(
    form=BatchCustomerOrderTemplateForm, extra=0
)
