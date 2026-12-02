import pytest

from bakeup.newsletter.models import Audience, Contact
from bakeup.users.tests.factories import UserFactory


@pytest.fixture
def newsletter_tenant(tenant_db):
    # The client setting is cached on the tenant and outlives the rollback of
    # the test, so it is put back by hand.
    setting = tenant_db.clientsetting
    setting.refresh_from_db()
    was_enabled = setting.is_newsletter_enabled
    setting.is_newsletter_enabled = True
    setting.save()
    yield tenant_db
    setting.is_newsletter_enabled = was_enabled


# Signing up failed with an IntegrityError on a tenant with the newsletter
# enabled and no default audience (Sentry BAKEUP-STAGING-2B).
@pytest.mark.parametrize(
    "audiences, joined",
    [
        ([("Alle", True), ("Händler", False)], ["Alle"]),
        ([("Händler", False)], []),
        ([], []),
    ],
)
def test_new_user_becomes_a_contact_of_the_default_audience_if_there_is_one(
    newsletter_tenant, audiences, joined
):
    for name, is_default in audiences:
        Audience.objects.create(name=name, is_default=is_default)

    user = UserFactory(email="jörg@example.com")

    contact = Contact.objects.get(user=user)
    assert contact.email == "jörg@example.com"
    assert list(contact.audiences.values_list("name", flat=True)) == joined
