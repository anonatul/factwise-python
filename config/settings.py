"""
Django settings for the FactWise assessment project.

The application is a JSON API. Application data is persisted as local files
under db/, so Django is used as the HTTP layer rather than as an ORM-backed
web application.
"""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# SECURITY WARNING: this key is for local development only.
SECRET_KEY = 'django-insecure-ijemp599z23@f^9w6h-h@s9spfpbp===4o7rm+en1q1qtx71j!'

DEBUG = True

ALLOWED_HOSTS = ['localhost', '127.0.0.1']

INSTALLED_APPS = [
    'api',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

# API only: there are no HTML templates.
TEMPLATES = []

WSGI_APPLICATION = 'config.wsgi.application'

# The assessment requires local file storage, so Django's ORM is not used for
# application data. Django still expects a database connection for management
# commands, so keep an in-memory SQLite placeholder that never stores app data.
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True
