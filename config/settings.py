"""
Django settings for AI-Powered Online Learning Management Platform.
Configured for production (Render, PostgreSQL, Cloudflare R2, Razorpay)
with local SQLite fallback.
"""

import os
from pathlib import Path
from urllib.parse import urlsplit
import dj_database_url
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables
load_dotenv(BASE_DIR / '.env')

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.getenv('SECRET_KEY', 'django-insecure-edtech-lms-production-fallback-key-change-me')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.getenv('DEBUG', 'True').lower() in ('true', '1', 't')

ALLOWED_HOSTS = []
for _host in os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1,0.0.0.0,.onrender.com').split(','):
    _host = _host.strip().replace('https://', '').replace('http://', '').split('/')[0]
    if _host and _host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_host)
_render_hostname = os.getenv('RENDER_EXTERNAL_HOSTNAME', '').strip()
if _render_hostname and _render_hostname not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_render_hostname)

# CSRF Trusted Origins (auto-normalizes origins and adds Render external URL)
csrf_origins = os.getenv('CSRF_TRUSTED_ORIGINS', 'https://*.onrender.com,http://localhost:8000,http://127.0.0.1:8000')
CSRF_TRUSTED_ORIGINS = []
for _origin in csrf_origins.split(','):
    _origin = _origin.strip()
    if not _origin:
        continue
    if '://' not in _origin:
        _origin = f"https://{_origin.lstrip('/')}"
    if _origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(_origin)

_render_external_url = os.getenv('RENDER_EXTERNAL_URL', '').strip().rstrip('/')
if _render_external_url and _render_external_url not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append(_render_external_url)

SITE_URL = (os.getenv('SITE_URL', '').strip() or _render_external_url or 'http://127.0.0.1:8000').rstrip('/')

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',

    # Third-party apps
    'rest_framework',

    # LMS Applications
    'core.apps.CoreConfig',
    'accounts.apps.AccountsConfig',
    'courses.apps.CoursesConfig',
    'enrollments.apps.EnrollmentsConfig',
    'payments.apps.PaymentsConfig',
    'videos.apps.VideosConfig',
    'live_classes.apps.LiveClassesConfig',
    'progress.apps.ProgressConfig',
    'assessments.apps.AssessmentsConfig',
    'certificates.apps.CertificatesConfig',
    'chatbot.apps.ChatbotConfig',
    'interviews.apps.InterviewsConfig',
    'analytics.apps.AnalyticsConfig',
    'whatsapp_integration.apps.WhatsappIntegrationConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.locale.LocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'core.middleware.TimezoneMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'analytics.middleware.ObservabilityMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.template.context_processors.i18n',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.global_platform_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# Database
DB_ENGINE = os.getenv('DB_ENGINE', '').strip().lower()
DATABASE_URL = os.getenv('DATABASE_URL', '').strip().strip('"').strip("'")
if DATABASE_URL and DB_ENGINE != 'sqlite':
    _db_host = (urlsplit(DATABASE_URL).hostname or '').lower()
    _ssl_require = (
        not DATABASE_URL.startswith('sqlite')
        and '.' in _db_host
        and 'sslmode=' not in DATABASE_URL.lower()
    )
    DATABASES = {
        'default': dj_database_url.config(
            default=DATABASE_URL,
            conn_max_age=600,
            conn_health_checks=True,
            ssl_require=_ssl_require,
        )
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# Custom User Model
AUTH_USER_MODEL = 'accounts.CustomUser'

# Password validation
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
LANGUAGE_CODE = 'en'
LANGUAGES = [
    ('en', 'English'),
    ('te', 'తెలుగు (Telugu)'),
    ('kn', 'ಕನ್ನಡ (Kannada)'),
]
LOCALE_PATHS = [BASE_DIR / 'locale']
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

# Media files
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
os.makedirs(MEDIA_ROOT, exist_ok=True)

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Authentication URLs
LOGIN_URL = 'accounts:login'
LOGIN_REDIRECT_URL = 'core:dashboard_router'
LOGOUT_REDIRECT_URL = 'core:home'

# REST Framework settings
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
}

# Cloudflare R2 / S3 Configuration
CLOUDFLARE_R2_ACCOUNT_ID = os.getenv('CLOUDFLARE_R2_ACCOUNT_ID', '')
CLOUDFLARE_R2_ACCESS_KEY_ID = os.getenv('CLOUDFLARE_R2_ACCESS_KEY_ID', '')
CLOUDFLARE_R2_SECRET_ACCESS_KEY = os.getenv('CLOUDFLARE_R2_SECRET_ACCESS_KEY', '')
CLOUDFLARE_R2_BUCKET_NAME = os.getenv('CLOUDFLARE_R2_BUCKET_NAME', '')
CLOUDFLARE_R2_ENDPOINT_URL = os.getenv('CLOUDFLARE_R2_ENDPOINT_URL', '')
CLOUDFLARE_R2_PUBLIC_DOMAIN = os.getenv('CLOUDFLARE_R2_PUBLIC_DOMAIN', '')

# YouTube Data API v3 Configuration
YOUTUBE_API_KEY = os.getenv('YOUTUBE_API_KEY', '')

# Razorpay Configuration
RAZORPAY_KEY_ID = os.getenv('RAZORPAY_KEY_ID', 'rzp_test_placeholder')
RAZORPAY_KEY_SECRET = os.getenv('RAZORPAY_KEY_SECRET', 'placeholder_secret')
RAZORPAY_WEBHOOK_SECRET = os.getenv('RAZORPAY_WEBHOOK_SECRET', 'placeholder_webhook_secret')

# WhatsApp Business App - Click-to-Chat Integration (Option C)
WHATSAPP_ENABLED = os.getenv('WHATSAPP_ENABLED', 'False').lower() in ('true', '1', 't')
WHATSAPP_INTEGRATION_TYPE = (os.getenv('WHATSAPP_INTEGRATION_TYPE', 'click_to_chat') or 'click_to_chat').strip().lower()
WHATSAPP_PHONE_NUMBER = os.getenv('WHATSAPP_PHONE_NUMBER', '').strip()
WHATSAPP_BASE_URL = (os.getenv('WHATSAPP_BASE_URL', 'https://wa.me') or 'https://wa.me').strip().rstrip('/')
WHATSAPP_DEFAULT_COUNTRY_CODE = ''.join(ch for ch in os.getenv('WHATSAPP_DEFAULT_COUNTRY_CODE', '91') if ch.isdigit()) or '91'
WHATSAPP_DEFAULT_LANGUAGE = os.getenv('WHATSAPP_DEFAULT_LANGUAGE', 'en').strip() or 'en'

# Cloud API is intentionally disabled for Option C (Click-to-Chat without API).
WHATSAPP_CLOUD_API_ENABLED = (
    os.getenv('WHATSAPP_CLOUD_API_ENABLED', 'False').lower() in ('true', '1', 't')
    and WHATSAPP_INTEGRATION_TYPE != 'click_to_chat'
)

# Legacy Cloud API settings remain optional (empty defaults) so Option C starts
# cleanly without Meta credentials and makes zero Cloud API network calls.
WHATSAPP_ACCESS_TOKEN = os.getenv('WHATSAPP_ACCESS_TOKEN', '')
WHATSAPP_PHONE_NUMBER_ID = os.getenv('WHATSAPP_PHONE_NUMBER_ID', '')
WHATSAPP_BUSINESS_ACCOUNT_ID = os.getenv('WHATSAPP_BUSINESS_ACCOUNT_ID', '')
WHATSAPP_API_VERSION = os.getenv('WHATSAPP_API_VERSION', 'v27.0').strip('/')
WHATSAPP_VERIFY_TOKEN = os.getenv('WHATSAPP_VERIFY_TOKEN', '')
WHATSAPP_APP_SECRET = os.getenv('WHATSAPP_APP_SECRET', '')
WHATSAPP_OTP_TEMPLATE = os.getenv('WHATSAPP_OTP_TEMPLATE', 'skillcraft_otp')
WHATSAPP_PAYMENT_TEMPLATE = os.getenv('WHATSAPP_PAYMENT_TEMPLATE', 'skillcraft_payment')
WHATSAPP_JOB_TEMPLATE = os.getenv('WHATSAPP_JOB_TEMPLATE', 'skillcraft_job')
WHATSAPP_API_TIMEOUT = int(os.getenv('WHATSAPP_API_TIMEOUT', 30))

# AI Service Configuration
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '')
AI_MODEL_NAME = os.getenv('AI_MODEL_NAME', 'gemini-2.5-flash')

# ==============================================================================
# Email Service Configuration (Gmail API OAuth 2.0 + SMTP Fallback)
# ==============================================================================
GMAIL_CREDENTIALS_FILE = os.getenv('GMAIL_CREDENTIALS_FILE', str(BASE_DIR / 'gmail_credentials.json'))
GMAIL_TOKEN_FILE = os.getenv('GMAIL_TOKEN_FILE', str(BASE_DIR / 'gmail_token.json'))
GMAIL_SENDER_EMAIL = os.getenv('GMAIL_SENDER_EMAIL', 'SkillCraftAIHub@gmail.com')

_HAS_GMAIL_CLIENT = (
    os.path.exists(BASE_DIR / GMAIL_CREDENTIALS_FILE if not os.path.isabs(GMAIL_CREDENTIALS_FILE) else GMAIL_CREDENTIALS_FILE)
    or bool(os.getenv('GMAIL_CREDENTIALS_JSON', '').strip())
    or (bool(os.getenv('GMAIL_CLIENT_ID', '').strip()) and bool(os.getenv('GMAIL_CLIENT_SECRET', '').strip()))
)
_HAS_GMAIL_TOKEN = (
    os.path.exists(BASE_DIR / GMAIL_TOKEN_FILE if not os.path.isabs(GMAIL_TOKEN_FILE) else GMAIL_TOKEN_FILE)
    or bool(os.getenv('GMAIL_TOKEN_JSON', '').strip())
    or bool(os.getenv('GMAIL_REFRESH_TOKEN', '').strip())
)
_HAS_GMAIL_OAUTH_CONFIG = _HAS_GMAIL_CLIENT and _HAS_GMAIL_TOKEN

# Dynamic Backend Selection:
# - When Google OAuth 2.0 client credentials (gmail_credentials.json) are configured:
#   Uses core.email_backend.GmailOAuth2EmailBackend (sends via Gmail API v1 when authorized,
#   or falls back to SMTP / console backend cleanly).
# - Otherwise: console.EmailBackend in DEBUG=True, smtp.EmailBackend in DEBUG=False.
# - An explicit EMAIL_BACKEND environment variable overrides this default if specified.
if _HAS_GMAIL_OAUTH_CONFIG:
    _DEFAULT_EMAIL_BACKEND = 'core.email_backend.GmailOAuth2EmailBackend'
else:
    _DEFAULT_EMAIL_BACKEND = (
        'django.core.mail.backends.console.EmailBackend'
        if DEBUG
        else 'django.core.mail.backends.smtp.EmailBackend'
    )
EMAIL_BACKEND = os.getenv('EMAIL_BACKEND', _DEFAULT_EMAIL_BACKEND)

# SMTP Connection Settings
# ------------------------------------------------------------------------------
# WARNING regarding smtp.gmail.com:
# 1. Google SMTP automatically overrides and rewrites the DEFAULT_FROM_EMAIL header
#    with the authenticated EMAIL_HOST_USER address, which can override custom branding
#    (e.g., support@skillcraft-ai.com).
# 2. Gmail enforces a strict 500 emails/day quota and requires 2-Factor Authentication
#    along with a dedicated 16-character "App Password" rather than your account password.
#
# Production Scale Recommendation:
# For production student verification, onboarding, and transactional emails, use
# dedicated transactional providers like SendGrid (smtp.sendgrid.net), Mailgun
# (smtp.mailgun.org), or Amazon SES with authenticated SPF, DKIM, and DMARC records.
# ------------------------------------------------------------------------------
EMAIL_HOST = os.getenv('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', 587))
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'True').lower() in ('true', '1', 't')
EMAIL_USE_SSL = os.getenv('EMAIL_USE_SSL', 'False').lower() in ('true', '1', 't')
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'SkillCraft.AI <SkillCraftAIHub@gmail.com>')
SERVER_EMAIL = os.getenv('SERVER_EMAIL', DEFAULT_FROM_EMAIL)
EMAIL_TIMEOUT = int(os.getenv('EMAIL_TIMEOUT', 10))

# Firebase Admin SDK Configuration
FIREBASE_PROJECT_ID = os.getenv('FIREBASE_PROJECT_ID', 'skillcraft-ai-61060')
FIREBASE_WEB_API_KEY = os.getenv('FIREBASE_WEB_API_KEY', '')
GOOGLE_APPLICATION_CREDENTIALS = os.getenv('GOOGLE_APPLICATION_CREDENTIALS', str(BASE_DIR / 'firebase-service-account.json'))

# Security & Referrer Policies for YouTube Video Embeds (Resolves YouTube Error 153)
# 'strict-origin-when-cross-origin' passes the origin (e.g. http://127.0.0.1:8000 or production domain)
# to cross-origin HTTPS requests like YouTube iframe embeds so YouTube can verify embed authorization.
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin-allow-popups'

# Security settings in production
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r'^health/?$']
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_CONTENT_TYPE_NOSNIFF = True

# Production-safe console logging for Render (no secret values logged)
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'standard': {
            'format': '%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'standard',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'WARNING' if not DEBUG else 'INFO',
    },
    'loggers': {
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}
