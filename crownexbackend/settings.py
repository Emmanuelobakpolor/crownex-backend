"""
Django settings for crownexbackend project.
"""

import os
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / '.env')


# See https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
# Set a real SECRET_KEY in the environment for any deployed instance.
SECRET_KEY = os.environ.get(
    'SECRET_KEY', 'django-insecure-qd6c%1itpy)p51lifdd1i5ujav^h)eif6=wd3s16$l)itx&#q+'
)

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get('DEBUG', 'False').lower() == 'true'

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get('ALLOWED_HOSTS', 'localhost,127.0.0.1,10.0.2.2,0.0.0.0').split(',')
    if h.strip()
]

# Railway assigns a public domain at deploy time; trust it automatically.
_railway_domain = os.environ.get('RAILWAY_PUBLIC_DOMAIN')
if _railway_domain:
    ALLOWED_HOSTS.append(_railway_domain)

CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split(',') if o.strip()
]
if _railway_domain:
    CSRF_TRUSTED_ORIGINS.append(f'https://{_railway_domain}')

# Railway terminates TLS at the edge and proxies to the app over HTTP.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = True
SECURE_SSL_REDIRECT = not DEBUG


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'cloudinary_storage',
    'django.contrib.staticfiles',
    'cloudinary',
    # Third-party
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    # Local
    'accounts',
    'wallet',
    'vtu',
    'giftcards',
    'crypto',
    'kyc',
    'cards',
    'adminpanel',
    'support',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'crownexbackend.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'crownexbackend.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.0/ref/settings/#databases
# Railway injects DATABASE_URL when a Postgres plugin is attached; falls
# back to local sqlite when it's absent (local dev).

DATABASES = {
    'default': dj_database_url.config(
        default=f'sqlite:///{BASE_DIR / "db.sqlite3"}',
        conn_max_age=600,
    )
}


# Custom user model
AUTH_USER_MODEL = 'accounts.User'


# Password validation
# https://docs.djangoproject.com/en/6.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 8},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.0/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.0/howto/static-files/

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

# User-uploaded media (profile pictures) — Railway's filesystem is ephemeral,
# so these go to Cloudinary when configured. Falls back to local disk when
# the env vars are absent (local dev, no Cloudinary account needed).
CLOUDINARY_STORAGE = {
    'CLOUD_NAME': os.environ.get('CLOUDINARY_CLOUD_NAME', ''),
    'API_KEY': os.environ.get('CLOUDINARY_API_KEY', ''),
    'API_SECRET': os.environ.get('CLOUDINARY_API_SECRET', ''),
}

STORAGES = {
    'default': {
        'BACKEND': (
            'cloudinary_storage.storage.MediaCloudinaryStorage'
            if CLOUDINARY_STORAGE['CLOUD_NAME']
            else 'django.core.files.storage.FileSystemStorage'
        ),
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}


# Logging — plain console output so errors (e.g. Quidax/Flutterwave/PluginNG
# failures) actually show up in Railway's captured logs instead of relying
# on Python's implicit last-resort stderr handler.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'WARNING',
    },
    'loggers': {
        'crypto': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'wallet': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}


# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# Django REST Framework
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_RENDERER_CLASSES': (
        'rest_framework.renderers.JSONRenderer',
    ),
    'EXCEPTION_HANDLER': 'rest_framework.views.exception_handler',
    # Rate limiting. AnonRateThrottle/UserRateThrottle give a baseline cap on
    # every endpoint; the named scopes below are applied to the sensitive,
    # unauthenticated auth endpoints via `throttle_scope` on their views.
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
        'rest_framework.throttling.ScopedRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'anon': '60/min',
        'user': '120/min',
        # Sensitive auth actions — tight caps to stop enumeration/abuse.
        'auth_register': '5/min',
        'auth_otp_verify': '10/min',
        'auth_otp_resend': '3/min',
        'auth_complete_profile': '5/min',
        'auth_login': '10/min',
        'auth_password_reset': '5/min',
    },
}


# Simple JWT
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=60),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
    'AUTH_TOKEN_CLASSES': ('rest_framework_simplejwt.tokens.AccessToken',),
}


# CORS — wide open in dev; explicit allowlist required in production
# (mobile clients aren't subject to CORS, this mainly matters for Flutter web
# and the admin dashboard). Defaults to the deployed admin panel so it works
# out of the box; override CORS_ALLOWED_ORIGINS to add more.
CORS_ALLOW_ALL_ORIGINS = DEBUG
CORS_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.environ.get(
        'CORS_ALLOWED_ORIGINS', 'https://crownex-admin.vercel.app'
    ).split(',')
    if o.strip()
]
CORS_ALLOW_CREDENTIALS = True


# Email — sent through Resend's HTTP API when RESEND_API_KEY is set
# (accounts/resend_backend.py); otherwise falls back to EMAIL_BACKEND,
# which defaults to console (OTP prints in runserver output).
# Stripped: a pasted key with a trailing newline/space is rejected.
RESEND_API_KEY = os.environ.get('RESEND_API_KEY', '').strip()
if RESEND_API_KEY:
    EMAIL_BACKEND = 'accounts.resend_backend.ResendEmailBackend'
else:
    EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend')
# Fail fast instead of hanging the request if the email API stalls.
EMAIL_TIMEOUT = int(os.environ.get('EMAIL_TIMEOUT', 15))
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'CrownEx <noreply@crownexapp.com>')

# Who gets emailed when money stops flowing on its own (missed deposit
# webhooks, failed settlements, a stale worker) — see crypto/alerts.py.
# Comma-separated. Unset = alerts are only logged.
OPS_ALERT_EMAILS = [e.strip() for e in os.environ.get('OPS_ALERT_EMAILS', '').split(',') if e.strip()]

# The worker must check in this often, on the same commit as web, or
# GET /api/crypto/health/ answers 503 — point an uptime monitor at it.
WORKER_HEARTBEAT_MAX_AGE_SECONDS = int(os.environ.get('WORKER_HEARTBEAT_MAX_AGE_SECONDS', '300'))


# Admin panel — shared secret required by POST /api/admin/create/ to
# bootstrap the first admin account via Postman (see adminpanel/views.py).
# Set a long random value in production; the endpoint refuses to run without
# one configured.
ADMIN_REGISTRATION_SECRET = os.environ.get('ADMIN_REGISTRATION_SECRET', '')


# OTP settings
OTP_LENGTH = 4
OTP_EXPIRY_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60


# Flutterwave — NGN wallet deposits/withdrawals (wallet app).
# Secret key and webhook hash are server-only; never expose them to the app.
APP_NAME = os.environ.get('APP_NAME', 'CrownEx')
FLW_BASE_URL = os.environ.get('FLW_BASE_URL', 'https://api.flutterwave.com/v3')
FLW_SECRET_KEY = os.environ.get('FLW_SECRET_KEY', '')
FLW_PUBLIC_KEY = os.environ.get('FLW_PUBLIC_KEY', '')
FLW_WEBHOOK_HASH = os.environ.get('FLW_WEBHOOK_HASH', '')


# PluginNG — VTU purchases: airtime, data (vtu app).
# PluginNG has no long-lived API key — auth is a bearer token from POST
# /login that goes stale on its own schedule (observed invalidation with no
# clear time-based cause). So we authenticate with the account credentials
# ourselves and cache the resulting token (see vtu/pluginng.py) instead of
# storing a token by hand, which had no way to recover once it went stale.
# Webhook secret is a random string you set both here and as a path segment
# in PluginNG's webhook URL config, since PluginNG doesn't sign its webhook
# payloads.
PLUGINNG_BASE_URL = os.environ.get('PLUGINNG_BASE_URL', 'https://pluginng.com/api')
PLUGINNG_EMAIL = os.environ.get('PLUGINNG_EMAIL', '')
PLUGINNG_PASSWORD = os.environ.get('PLUGINNG_PASSWORD', '')
PLUGINNG_WEBHOOK_SECRET = os.environ.get('PLUGINNG_WEBHOOK_SECRET', '')


# Reloadly — digital gift cards (giftcards app): Apple/iTunes, Amazon,
# Google Play, etc. Auth is OAuth2 client_credentials (see
# giftcards/reloadly.py); RELOADLY_NGN_PER_USD is our own app-controlled
# FX rate, not something Reloadly provides.
# Strip stray whitespace/quotes pasted into dashboard variables — a
# trailing space on RELOADLY_SANDBOX would otherwise silently flip us to
# the live host, and Reloadly answers mismatched credentials with a bare
# 401 "Access Denied".
RELOADLY_CLIENT_ID = os.environ.get('RELOADLY_CLIENT_ID', '').strip().strip('"\'')
RELOADLY_CLIENT_SECRET = os.environ.get('RELOADLY_CLIENT_SECRET', '').strip().strip('"\'')
RELOADLY_SANDBOX = (
    os.environ.get('RELOADLY_SANDBOX', 'true').strip().strip('"\'').lower() == 'true'
)
try:
    # Railway variables set to blank still exist as '', which Decimal('')
    # can't parse — fall back to the default instead of crashing startup.
    RELOADLY_NGN_PER_USD = Decimal(os.environ.get('RELOADLY_NGN_PER_USD') or '1700')
except InvalidOperation:
    RELOADLY_NGN_PER_USD = Decimal('1700')
RELOADLY_WEBHOOK_SECRET = os.environ.get('RELOADLY_WEBHOOK_SECRET', '')


# Quidax — crypto trading (crypto app): market execution, sub-account
# deposit addresses, on-chain withdrawals, and webhooks. Quidax is never
# the source of truth for a user's balance — that's CryptoWallet in our
# own DB (see crypto/models.py); Quidax is only used to move money.
# QUIDAX_USER_ID='me' trades on the master/business account by default.
QUIDAX_SECRET_KEY = os.environ.get('QUIDAX_SECRET_KEY', '')
QUIDAX_USER_ID = os.environ.get('QUIDAX_USER_ID', 'me')
QUIDAX_WEBHOOK_SECRET = os.environ.get('QUIDAX_WEBHOOK_SECRET', '')
# The master account's real Quidax user id (from GET /users/me) — the
# fund_uid deposits are swept to. 'me' only works in a URL path, not as a
# transfer destination. Left blank, it's looked up once per process.
QUIDAX_MASTER_ACCOUNT_ID = os.environ.get('QUIDAX_MASTER_ACCOUNT_ID', '')

# Quidax Instant Swap (crypto -> crypto in one quoted conversion). Off by
# default: run `manage.py probe_quidax_swap` and one small real swap before
# turning it on. While off, swaps use the two-leg NGN route and swap-only
# coins (BNB, DOGE, ...) are hidden.
QUIDAX_INSTANT_SWAP_ENABLED = os.environ.get('QUIDAX_INSTANT_SWAP_ENABLED', '').lower() in ('1', 'true', 'yes')
# Buys through Instant Swap (NGN -> coin, priced by whole naira spent)
# instead of a market order — NGN markets refuse market orders whose naira
# total has kobo ("price or quantity precision exceeds maximum limit").
# Off by default: check `manage.py probe_quidax_swap` shows ngn-><coin> OK
# for every coin you sell, and do one small real buy, before turning it on.
QUIDAX_INSTANT_BUY_ENABLED = os.environ.get('QUIDAX_INSTANT_BUY_ENABLED', '').lower() in ('1', 'true', 'yes')
# When Instant Swap can't quote a pair, fall back to selling into NGN and
# buying the destination (both coins need NGN markets). The quote records
# which route it used, so the user always confirms the route they're shown.
CRYPTO_SWAP_NGN_FALLBACK = os.environ.get('CRYPTO_SWAP_NGN_FALLBACK', 'true').lower() in ('1', 'true', 'yes')
# How far (percent) Quidax's execution-time quote may fall below the price
# the user confirmed before the swap is refused with price_changed.
CRYPTO_SWAP_MAX_SLIPPAGE_PERCENT = Decimal(os.environ.get('CRYPTO_SWAP_MAX_SLIPPAGE_PERCENT') or '1')
# How long a swap request waits for Quidax to report the conversion done
# before answering "processing" and leaving it to the webhook/reconciler.
QUIDAX_INSTANT_SWAP_WAIT_SECONDS = int(os.environ.get('QUIDAX_INSTANT_SWAP_WAIT_SECONDS') or '6')

# Dojah — identity verification (KYC) for virtual card eligibility.
# Secret key is server-only; never sent to the Flutter app. Sandbox first
# (sandbox.dojah.io, test NIN 70123456789), switch DOJAH_BASE_URL to
# api.dojah.io + live keys after compliance activation on the dashboard.
DOJAH_APP_ID = os.environ.get('DOJAH_APP_ID', '')
DOJAH_SECRET_KEY = os.environ.get('DOJAH_SECRET_KEY', '')
DOJAH_BASE_URL = os.environ.get('DOJAH_BASE_URL', 'https://sandbox.dojah.io')


# Bitnob — USD virtual card issuing (cards app). Auth is HMAC-SHA256
# request signing (not a static bearer secret like the other integrations
# here) — see cards/bitnob.py for the signing function. CLIENT_SECRET is
# server-only and never sent to the Flutter app.
BITNOB_CLIENT_ID = os.environ.get('BITNOB_CLIENT_ID', '')
BITNOB_CLIENT_SECRET = os.environ.get('BITNOB_CLIENT_SECRET', '')
BITNOB_BASE_URL = os.environ.get('BITNOB_BASE_URL', 'https://api.bitnob.com')
# RSA private key (PEM) matching the public key registered with Bitnob via
# `manage.py setup_card_encryption`. Used only to decrypt card details on
# demand; never stored in the database. Newlines may be given as literal \n.
def _normalize_pem(raw: str) -> str:
    """Rebuilds a clean PEM from however it was pasted into the host's
    variables UI: stray 'NAME=' prefix, quotes, literal \\n, or lost newlines."""
    import re

    match = re.search(
        r'-----BEGIN ([A-Z ]*PRIVATE KEY)-----(.*?)-----END \1-----', raw, flags=re.DOTALL
    )
    if match:
        label, body = match.group(1), match.group(2)
    else:
        # Armor lines missing (partial paste): treat the whole value as the
        # base64 body of a PKCS#8 key, dropping any 'NAME=' prefix.
        label, body = 'PRIVATE KEY', raw.split('=', 1)[1] if raw.startswith('BITNOB_') else raw
    body = re.sub(r'[^A-Za-z0-9+/=]', '', body.replace('\\n', ''))
    if not body:
        return ''
    lines = '\n'.join(body[i:i + 64] for i in range(0, len(body), 64))
    return f'-----BEGIN {label}-----\n{lines}\n-----END {label}-----\n'


BITNOB_CARD_PRIVATE_KEY_PEM = _normalize_pem(os.environ.get('BITNOB_CARD_PRIVATE_KEY_PEM', ''))
try:
    BITNOB_NGN_PER_USD = Decimal(os.environ.get('BITNOB_NGN_PER_USD') or '1600')
except InvalidOperation:
    BITNOB_NGN_PER_USD = Decimal('1600')


# App-controlled USD->NGN rate used only to convert each fee row's flat_usd
# into NGN at quote time — independent of RELOADLY_NGN_PER_USD above.
try:
    NGN_PER_USD = Decimal(os.environ.get('NGN_PER_USD') or '1600')
except InvalidOperation:
    NGN_PER_USD = Decimal('1600')

try:
    CRYPTO_WITHDRAW_DAILY_LIMIT_NGN = Decimal(
        os.environ.get('CRYPTO_WITHDRAW_DAILY_LIMIT_NGN') or '2000000'
    )
except InvalidOperation:
    CRYPTO_WITHDRAW_DAILY_LIMIT_NGN = Decimal('2000000')

# Bank-transfer fallback for crypto buys when a user has insufficient
# wallet balance and Flutterwave isn't configured. Leave unset to disable
# this path entirely — buy orders will just report bank_details as null.
CRYPTO_BANK_ACCOUNT_NAME = os.environ.get('CRYPTO_BANK_ACCOUNT_NAME', '')
CRYPTO_BANK_ACCOUNT_NUMBER = os.environ.get('CRYPTO_BANK_ACCOUNT_NUMBER', '')
CRYPTO_BANK_NAME = os.environ.get('CRYPTO_BANK_NAME', '')
