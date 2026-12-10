"""
Base settings to build other settings files upon.
"""

from pathlib import Path

import environ
from django.contrib.messages import constants as messages
from django.urls import reverse_lazy

ROOT_DIR = Path(__file__).resolve(strict=True).parent.parent.parent
# bakeup/
APPS_DIR = ROOT_DIR / "bakeup"
env = environ.Env()

# OS environment variables take precedence over variables from .env
env.read_env(str(ROOT_DIR / ".env"))

# GENERAL
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#debug
DEBUG = env.bool("DJANGO_DEBUG", False)
# Lets manage.py create_example_days write into the database. Off unless the
# environment turns it on, so the command does nothing on production.
EXAMPLE_DATA_ALLOWED = env.bool("DJANGO_EXAMPLE_DATA_ALLOWED", False)
# Local time zone. Choices are
# http://en.wikipedia.org/wiki/List_of_tz_zones_by_name
# though not all of them may be available with every OS.
# In Windows, this must be set to your system time zone.
TIME_ZONE = "Europe/Berlin"
# https://docs.djangoproject.com/en/dev/ref/settings/#language-code
LANGUAGE_CODE = "de-DE"
# https://docs.djangoproject.com/en/dev/ref/settings/#site-id
SITE_ID = 1
# https://docs.djangoproject.com/en/dev/ref/settings/#use-i18n
USE_I18N = True
# https://docs.djangoproject.com/en/dev/ref/settings/#use-l10n
# https://docs.djangoproject.com/en/dev/ref/settings/#use-tz
USE_TZ = True
# https://docs.djangoproject.com/en/dev/ref/settings/#locale-paths
LOCALE_PATHS = [str(ROOT_DIR / "locale")]

LANGUAGES = [
    ("de", "Deutsch"),
    ("de-DE@formal", "Deutsch formal"),
    ("en", "Englisch"),
]

# DATABASES
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#databases

DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgres:///bakeup",
    ),
}
DATABASES["default"]["ATOMIC_REQUESTS"] = True
DATABASES["default"]["ENGINE"] = "django_tenants.postgresql_backend"
# https://docs.djangoproject.com/en/stable/ref/settings/#std:setting-DEFAULT_AUTO_FIELD
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

DATABASE_ROUTERS = ("django_tenants.routers.TenantSyncRouter",)

# URLS
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#root-urlconf
ROOT_URLCONF = "config.urls"
# https://docs.djangoproject.com/en/dev/ref/settings/#wsgi-application
WSGI_APPLICATION = "config.wsgi.application"

# APPS
# ------------------------------------------------------------------------------
SHARED_APPS = [
    "django_tenants",
    "bakeup.core",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",  # Handy template tags
    "django.forms",
    "crispy_forms",
    "crispy_bootstrap5",
    "django_tables2",
    "treebeard",
    "django_bootstrap5",
    "modelcluster",
    "django_htmx",
    "djmoney",
]

TENANT_APPS = [
    "django.contrib.contenttypes",
    "taggit",
    "dal",
    "dal_select2",
    "sorl.thumbnail",
    "django.contrib.auth",
    "django.contrib.sessions",
    "wagtail.contrib.forms",
    "wagtail.contrib.redirects",
    "wagtail.contrib.settings",
    "wagtail.embeds",
    "wagtail.sites",
    "wagtail.users",
    "wagtail.snippets",
    "wagtail.documents",
    "wagtail.images",
    "wagtail.search",
    "wagtail.admin",
    "wagtail",
    "django.contrib.admin",
    "bakeup.shop",
    "bakeup.workshop",
    "bakeup.users",
    "bakeup.contrib",
    "bakeup.pages",
    "bakeup.newsletter",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "wagtailmenus",
    "djangoql",
    "wagtail_non_admin_draftail",
    "hijack",
    "hijack.contrib.admin",
]


# https://docs.djangoproject.com/en/dev/ref/settings/#installed-apps
INSTALLED_APPS = list(SHARED_APPS) + [
    app for app in TENANT_APPS if app not in SHARED_APPS
]


# MIGRATIONS
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#migration-modules
MIGRATION_MODULES = {"sites": "bakeup.contrib.sites.migrations"}

# AUTHENTICATION
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#authentication-backends
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "core.backends.TokenBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
# https://docs.djangoproject.com/en/dev/ref/settings/#auth-user-model
AUTH_USER_MODEL = "users.User"
# https://docs.djangoproject.com/en/dev/ref/settings/#login-redirect-url
LOGIN_REDIRECT_URL = "shop:user-profile"
LOGOUT_REDIRECT_URL = "/shop/"
# https://docs.djangoproject.com/en/dev/ref/settings/#login-url
LOGIN_URL = "login"

HONEYPOT_FIELD_NAME = "comment"

# PASSWORDS
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#password-hashers
PASSWORD_HASHERS = [
    # https://docs.djangoproject.com/en/dev/topics/auth/passwords/#using-argon2-with-django
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
]
# https://docs.djangoproject.com/en/dev/ref/settings/#auth-password-validators
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": (
            "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
        )
    },
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# MIDDLEWARE
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#middleware
MIDDLEWARE = [
    "django_tenants.middleware.main.TenantMainMiddleware",
    "bakeup.core.middleware.TenantSettingsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "bakeup.core.middleware.LocaleMiddleware",
    # "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    # "django.middleware.common.BrokenLinkEmailsMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "wagtail.contrib.redirects.middleware.RedirectMiddleware",
    "bakeup.core.middleware.PersistentFiltersMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "hijack.middleware.HijackUserMiddleware",
]

# STATIC
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#static-root
STATIC_ROOT = str(ROOT_DIR / "staticfiles")
# https://docs.djangoproject.com/en/dev/ref/settings/#static-url
STATIC_URL = "/static/"
# https://docs.djangoproject.com/en/dev/ref/contrib/staticfiles/#std:setting-STATICFILES_DIRS
STATICFILES_DIRS = [str(APPS_DIR / "static")]
# https://docs.djangoproject.com/en/dev/ref/contrib/staticfiles/#staticfiles-finders
STATICFILES_FINDERS = [
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
]

# MEDIA
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#media-root
MEDIA_ROOT = str(APPS_DIR / "media")
# https://docs.djangoproject.com/en/dev/ref/settings/#media-url
MEDIA_URL = "/media/"

# TEMPLATES
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#templates
TEMPLATES = [
    {
        # https://docs.djangoproject.com/en/dev/ref/settings/#std:setting-TEMPLATES-BACKEND
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # https://docs.djangoproject.com/en/dev/ref/settings/#dirs
        "DIRS": [str(APPS_DIR / "templates")],
        # https://docs.djangoproject.com/en/dev/ref/settings/#app-dirs
        # "APP_DIRS": True,
        "OPTIONS": {
            # https://django-tenants.readthedocs.io/en/latest/files.html#configuring-the-template-loaders
            "loaders": [
                "django_tenants.template.loaders.filesystem.Loader",  # Must be first
                "django.template.loaders.filesystem.Loader",
                "django.template.loaders.app_directories.Loader",
            ],
            # https://docs.djangoproject.com/en/dev/ref/settings/#template-context-processors
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.template.context_processors.i18n",
                "django.template.context_processors.media",
                "django.template.context_processors.static",
                "django.template.context_processors.tz",
                "django.contrib.messages.context_processors.messages",
                "wagtailmenus.context_processors.wagtailmenus",
                "wagtail.contrib.settings.context_processors.settings",
            ],
        },
    }
]

MULTITENANT_TEMPLATE_DIRS = [
    str(APPS_DIR / "tenant_templates/%s/"),
]

# https://docs.djangoproject.com/en/dev/ref/settings/#form-renderer
FORM_RENDERER = "django.forms.renderers.TemplatesSetting"

# http://django-crispy-forms.readthedocs.io/en/latest/install.html#template-packs
CRISPY_TEMPLATE_PACK = "bootstrap5"
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"

BOOTSTRAP5 = {
    "field_renderers": {
        "default": "core.renderers.CustomFieldRenderer",
    },
}

# FIXTURES
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#fixture-dirs
FIXTURE_DIRS = (str(APPS_DIR / "fixtures"),)

# SECURITY
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#session-cookie-httponly
SESSION_COOKIE_HTTPONLY = True
# https://docs.djangoproject.com/en/dev/ref/settings/#csrf-cookie-httponly
CSRF_COOKIE_HTTPONLY = False
# https://docs.djangoproject.com/en/dev/ref/settings/#secure-browser-xss-filter
SECURE_BROWSER_XSS_FILTER = True
# https://docs.djangoproject.com/en/dev/ref/settings/#x-frame-options
X_FRAME_OPTIONS = "DENY"

# EMAIL
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#email-backend
EMAIL_BACKEND = env(
    "DJANGO_EMAIL_BACKEND",
    default="django.core.mail.backends.smtp.EmailBackend",
)
# https://docs.djangoproject.com/en/dev/ref/settings/#email-timeout
EMAIL_TIMEOUT = 5

# ADMIN
# ------------------------------------------------------------------------------
# Django Admin URL.
ADMIN_URL = "admin/"
# https://docs.djangoproject.com/en/dev/ref/settings/#admins
ADMINS = [("""Matthias Brück and Niels Götsch""", "hi@bakeup.org")]
# https://docs.djangoproject.com/en/dev/ref/settings/#managers
MANAGERS = ADMINS

# LOGGING
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#logging
# See https://docs.djangoproject.com/en/dev/topics/logging for
# more details on how to customize your logging configuration.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": (
                "%(levelname)s %(asctime)s %(module)s "
                "%(process)d %(thread)d %(message)s"
            )
        }
    },
    "handlers": {
        "console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        }
    },
    "root": {"level": "INFO", "handlers": ["console"]},
}


# DJANGO_TABLES2_TEMPLATE = "django_tables2/bootstrap.html"

# DJANGO_TABLES2_TABLE_ATTRS = {
#     'class': 'table table-hover',
#     'thead': {
#         'class': 'table-light',
#     },
# }


TENANT_MODEL = "core.Client"  # app.Model

TENANT_DOMAIN_MODEL = "core.Domain"  # app.Model

SHOW_PUBLIC_IF_NO_TENANT_FOUND = True

# Rendered by TenantMainMiddleware when a host matches no tenant. Takes
# precedence over SHOW_PUBLIC_IF_NO_TENANT_FOUND, so unknown hosts get a clean
# 404 page instead of falling through to the public schema (where tenant-only
# tables like wagtailcore_site / pages_brandsettings don't exist -> 500).
DEFAULT_NOT_FOUND_TENANT_VIEW = "bakeup.core.views.tenant_not_found"

# Set the search_path only when the schema changes instead of before every
# query. Safe because no request switches the tenant mid-transaction.
TENANT_LIMIT_SET_CALLS = True

# Login is possible via both username and email
# (replaces the legacy ACCOUNT_AUTHENTICATION_METHOD = "username_email").
ACCOUNT_LOGIN_METHODS = {"username", "email"}
# Signup collects a required email + password; no username field
# (replaces ACCOUNT_EMAIL_REQUIRED / ACCOUNT_USERNAME_REQUIRED /
# ACCOUNT_SIGNUP_PASSWORD_ENTER_TWICE / ACCOUNT_SIGNUP_EMAIL_ENTER_TWICE).
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*"]
ACCOUNT_SESSION_REMEMBER = True
ACCOUNT_UNIQUE_EMAIL = True
# Don't leak whether an account exists on password reset. Together with
# EMAIL_UNKNOWN_ACCOUNTS = False this replaces the old CustomResetPasswordForm,
# which guarded against sending a reset mail to unknown email addresses.
ACCOUNT_PREVENT_ENUMERATION = True
ACCOUNT_EMAIL_UNKNOWN_ACCOUNTS = False

ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS = 14

ACCOUNT_ADAPTER = "bakeup.users.allauth.AccountAdapter"
ACCOUNT_FORMS = {
    "signup": "bakeup.users.forms.SignupForm",
    "login": "bakeup.users.forms.LoginForm",
}
# ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = True
ACCOUNT_USER_DISPLAY = lambda user: user.get_full_name()  # noqa
ACCOUNT_PASSWORD_INPUT_RENDER_VALUE = True

META_PRODUCT_CATEGORY_NAME = "META PRODUCTS"


PERSISTENT_FILTERS_URLS = [
    # You can use name urls
    reverse_lazy("workshop:product-list"),
    reverse_lazy("workshop:recipe-list"),
    reverse_lazy("workshop:order-list"),
    reverse_lazy("workshop:customer-list"),
]

PERSISTENT_FILTERS_EXCLUDE_QUERY_STRINGS = ["_export=csv"]

MESSAGE_TAGS = {
    messages.ERROR: "danger",
}
USER_REGISTRATION_FORM_FIELDS = {
    "first_name": {
        "label": "Vorname",
        "required": True,
        "max_length": 150,
    },
    "last_name": {
        "label": "Nachname",
        "required": True,
        "max_length": 150,
    },
    "point_of_sale": {
        "label": "Abholstation",
        "required": True,
    },
    "street": {
        "label": "Straße",
        "required": True,
        "max_length": 100,
    },
    "street_number": {
        "label": "Hausnummer",
        "required": True,
        "max_length": 10,
    },
    "postal_code": {
        "label": "PLZ",
        "required": True,
        "max_length": 10,
    },
    "city": {
        "label": "Stadt",
        "required": True,
        "max_length": 100,
    },
    "telephone_number": {
        "label": "Telefonnummer",
        "required": True,
        "max_length": 20,
    },
}

# WAGTAIL SETTINGS

# This is the human-readable name of your Wagtail install
# which welcomes users upon login to the Wagtail admin.
WAGTAIL_SITE_NAME = "Bakeup"

# Wagtail email notification format
WAGTAILADMIN_NOTIFICATION_USE_HTML = True

WAGTAIL_ENABLE_UPDATE_CHECK = False

# Reverse the default case-sensitive handling of tags
TAGGIT_CASE_INSENSITIVE = True

WAGTAILMENUS_FLAT_MENUS_HANDLE_CHOICES = (("footer", "Footer"),)

WAGTAILADMIN_RICH_TEXT_EDITORS = {
    "default": {
        "WIDGET": "wagtail.admin.rich_text.DraftailRichTextArea",
        "OPTIONS": {
            "features": [
                "h1",
                "h2",
                "h3",
                "h4",
                "h5",
                "h6",
                "bold",
                "italic",
                "ol",
                "ul",
                "hr",
                "link",
                "document-link",
                "image",
                "embed",
                "code",
                "blockquote",
            ]
        },
    },
    "email": {
        "WIDGET": "wagtail.admin.rich_text.DraftailRichTextArea",
        "OPTIONS": {
            "features": [
                "h1",
                "h2",
                "h3",
                "h4",
                "h5",
                "h6",
                "bold",
                "italic",
                "ol",
                "ul",
                "hr",
                "link",
                "document-link",
                "code",
                "blockquote",
            ]
        },
    },
}
# The lists of the workshop: tables/workshop_table.html puts the table in a
# card with its pagination and its empty state.
DJANGO_TABLES2_TEMPLATE = "tables/workshop_table.html"
DJANGO_TABLES2_TABLE_ATTRS = {
    "class": "table align-middle day-orders list-table",
}

CURRENCIES = ("EUR",)
DEMO_LOGIN_USER = "demo"
DEMO_LOGIN_PASSWORD = "demo"
WAGTAIL_NEWSLETTER_AUDIENCESEGMENT_MODEL = "newsletter.Segment"
WAGTAIL_NEWSLETTER_RECIPIENTS_MODEL = "newsletter.NewsletterRecipients"

WAGTAIL_NEWSLETTER_BACKEND = "newsletter.backend.SMTPEmailBackend"
WAGTAIL_NEWSLETTER_FROM_EMAIL = env(
    "WAGTAIL_NEWSLETTER_FROM_EMAIL", default="hi@bakeup.org"
)
WAGTAIL_NEWSLETTER_FROM_NAME = env(
    "WAGTAIL_NEWSLETTER_FROM_NAME", default="Matthias Brück"
)
WAGTAIL_NEWSLETTER_REPLY_TO = env(
    "WAGTAIL_NEWSLETTER_REPLY_TO", default="hi@bakeup.org"
)

WAGTAILADMIN_GLOBAL_EDIT_LOCK = True

NEWSLETTER_SUBSCRIBE_FORM_MSG_SUCCESS = "Vielen Dank für Ihre Anmeldung!"
NEWSLETTER_ACTIVATION_EMAIL_SUBJECT = "Aktiviere deinen Newsletter"
NEWSLETTER_ACTIVATION_REQUIRED_MSG = (
    " Wir haben Ihnen eine Email mit Bestätigungslink zugeschickt."
)
NEWSLETTER_SUBSCRIBE_FORM_MSG_FAILURE = (
    "Es ist ein Fehler aufgetreten. Bitte versuche es erneut."
)

TENANT_DEFAULT_EMAIL = "noreply@bakeup.org"
TENANT_DEFAULT_EMAIL_HOST = "v027131.kasserver.com"
TENANT_DEFAULT_EMAIL_PASSWORD = env("TENANT_DEFAULT_EMAIL_PASSWORD", default="")
TENANT_DEFAULT_EMAIL_USER = env("TENANT_DEFAULT_EMAIL_USER", default="")
TENANT_DEFAULT_EMAIL_PORT = env("TENANT_DEFAULT_EMAIL_PORT", default="587")
TENANT_DEFAULT_EMAIL_USE_TLS = env("TENANT_DEFAULT_EMAIL_USE_TLS", default=True)

# MAP
# ------------------------------------------------------------------------------
# Map of the points of sale: MapLibre GL JS with SmartMaps as tile source.
# Without a key there is no map anywhere. MAP_STYLE_URL can point to another
# style, {api_key} is replaced with the key.
SMARTMAPS_API_KEY = env("SMARTMAPS_API_KEY", default="")
MAP_STYLE_URL = env(
    "MAP_STYLE_URL",
    default=(
        "https://tiles.smartmaps.cloud/styles/v1/smartmaps/light/style.json"
        "?apiKey={api_key}"
    ),
)

# PRODUCTION PLAN
# ------------------------------------------------------------------------------
# Water temperature calculator: what a recipe or a plan doesn't set itself.
DOUGH_TEMPERATURE_DEFAULT = 26  # °C
MIXER_WARMING_DEFAULT = 0  # °C the mixer adds
INGREDIENT_TEMPERATURE_DEFAULT = 20  # °C
