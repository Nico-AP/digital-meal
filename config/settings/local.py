import sys
from pathlib import Path

import ddm.core

from .base import *  # noqa: F403
from .base import INSTALLED_APPS, MIDDLEWARE, env

# DEBUG
# ------------------------------------------------------------------------------
DEBUG = True

SITE_ID = 1

SESSION_COOKIE_DOMAIN = env.str("SESSION_COOKIE_DOMAIN", default=None)

# django-debug-toolbar - https://github.com/django-commons/django-debug-toolbar
# ------------------------------------------------------------------------------
if DEBUG:
    INSTALLED_APPS += [
        "debug_toolbar",
        "django_watchfiles",
        "django_browser_reload",
    ]
    MIDDLEWARE += [
        "django_browser_reload.middleware.BrowserReloadMiddleware",
        "debug_toolbar.middleware.DebugToolbarMiddleware",
    ]
    DEBUG_TOOLBAR_CONFIG = {
        "DISABLE_PANELS": [
            "debug_toolbar.panels.redirects.RedirectsPanel",
            # Disable profiling panel due to an issue with Python 3.12:
            # https://github.com/jazzband/django-debug-toolbar/issues/1875
            "debug_toolbar.panels.profiling.ProfilingPanel",
        ],
        "SHOW_TEMPLATE_CONTEXT": True,
    }
    INTERNAL_IPS = ["127.0.0.1"]


# DATABASE
# ------------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": "dm.sqlite",
    }
}


# E-MAIL SETTINGS
# ------------------------------------------------------------------------------
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"


# CELERY
# ------------------------------------------------------------------------------
CELERY_TASK_ALWAYS_EAGER = True  # tasks run inline, no worker needed


# DDM SETTINGS
# ------------------------------------------------------------------------------
WEBPACK_LOADER = {
    "DDM_UPLOADER": {
        "CACHE": False,
        "BUNDLE_DIR_NAME": "ddm_core/frontend/uploader/",
        "STATS_FILE": Path(ddm.core.__file__).parent
        / "static/ddm_core/frontend/uploader/webpack-stats.json",
        "POLL_INTERVAL": 0.1,
        "IGNORE": [r".+\.hot-update.js", r".+\.map"],
    },
    "DDM_QUESTIONNAIRE": {
        "CACHE": False,
        "BUNDLE_DIR_NAME": "ddm_core/frontend/questionnaire/",
        "STATS_FILE": Path(ddm.core.__file__).parent
        / "static/ddm_core/frontend/questionnaire/webpack-stats.json",
        "POLL_INTERVAL": 0.1,
        "IGNORE": [r".+\.hot-update.js", r".+\.map"],
    },
}

DDM_SETTINGS = {
    "EMAIL_PERMISSION_CHECK": r".*(\.|@).*\.ch$",
}


# TESTS
# ------------------------------------------------------------------------------
# Speed up password hashing when running "manage.py test"
if sys.argv[1:2] == ["test"]:
    PASSWORD_HASHERS = [
        "django.contrib.auth.hashers.MD5PasswordHasher",
    ]
