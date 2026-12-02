from .production import *  # noqa
from .production import env

INSTALLED_APPS += ["bandit"]  # noqa F405

EMAIL_BACKEND = "bandit.backends.smtp.HijackSMTPBackend"
BANDIT_EMAIL = env.list(
    "DJANGO_BANDIT_RCPTS",
    default=[
        "hi@brueck.io",
        "hi@bakeup.org",
    ],
)
BANDIT_WHITELIST = env.list(
    "DJANGO_BANDIT_WHITELIST", default=["brueck.io", "bakeup.org"]
)
