import os
import re
from datetime import timedelta
from pathlib import Path

from corsheaders.defaults import default_headers, default_methods
from decouple import Csv, config
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# ============================================================
# 1. CONFIGURATION PRINCIPALE
# ============================================================

SECRET_KEY = config("SECRET_KEY")

DEBUG = config(
    "DEBUG",
    default=False,
    cast=bool,
)

ALLOWED_HOSTS = config(
    "ALLOWED_HOSTS",
    default="127.0.0.1,localhost",
    cast=Csv(),
)

# ============================================================
# 2. ADMINISTRATION DJANGO
# ============================================================

DJANGO_ADMIN_PATH = config(
    "DJANGO_ADMIN_PATH",
    cast=str,
).strip()

if not re.fullmatch(
    r"[a-zA-Z0-9_-]+/",
    DJANGO_ADMIN_PATH,
):
    raise ImproperlyConfigured(
        "DJANGO_ADMIN_PATH doit être un chemin valide "
        "sans slash initial et avec un slash final."
    )

if DJANGO_ADMIN_PATH.lower() in {
    "admin/",
    "api/",
    "swagger/",
    "redoc/",
    "static/",
    "media/",
    "resend-confirmation-form/",
    "resend-confirmation-submit/",
}:
    raise ImproperlyConfigured(
        "DJANGO_ADMIN_PATH utilise un chemin réservé."
    )

# ============================================================
# 3. CONFIGURATION REGIONALE
# ============================================================

LANGUAGE_CODE = "fr-fr"

TIME_ZONE = config(
    "TIME_ZONE",
    default="UTC",
)

USE_I18N = True
USE_TZ = True


DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': config('DB_NAME'),
        'USER': config('DB_USER'),
        'PASSWORD': config('DB_PASSWORD'),
        'HOST': config('DB_HOST'),
        'PORT': config('DB_PORT'),
        'OPTIONS': {
            'sql_mode': 'STRICT_ALL_TABLES',
        },
    }
}


# ALLOWED_HOSTS = ['*']


# Application definition

INSTALLED_APPS = [
    
    # ========================================================
    # DJANGO
    # ========================================================
    'backend.admin_config.SecureAdminConfig',
    
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    
    # ========================================================
    # UTILISATEURS ET ADMINISTRATION
    # ========================================================
    "userauths.apps.UserauthsConfig",
    "administration",
    "staff",
    "person",
    
    #Custom Apps
    # 'userauths',
    # 'store',
    "store.apps.StoreConfig",
    'stock',
    'inventory',
    # 'sale',
    'sale.apps.SaleConfig',
    'e_commerce',
    'api',
    'vendor',
    'purchase.apps.PurchaseConfig',
    'compte_depot',
    'order',
    'stock_matiere_premiere',
    
    #depense
    "finance",
    'reparation',
    #Third Party App
    'rest_framework',
    # 'knox',
    'corsheaders',
    'drf_yasg',
    'django_rest_passwordreset',
    # 'qrcode'
    'rest_framework_simplejwt.token_blacklist',
    # for list display
    "django_filters",
]

MIDDLEWARE = [
    
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    # add
    "whitenoise.middleware.WhiteNoiseMiddleware",
    # Add Cors Middle ware here
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]


ROOT_URLCONF = 'backend.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

# WSGI_APPLICATION = 'backend.wsgi.application'



# --- DRF (fusion de tes deux blocs) ---
REST_FRAMEWORK = {
    "COERCE_DECIMAL_TO_STRING": True,
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "DEFAULT_PAGINATION_CLASS": ("backend.pagination.StandardPagination"),
    "DEFAULT_AUTHENTICATION_CLASSES": ("backend.authentication.SecureJWTAuthentication",),
    "DEFAULT_THROTTLE_RATES": {"registration": "5/hour", "login": "5/minute",},
}

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

LANGUAGE_CODE = "fr-fr"

# TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True

# --- Static / Media ---
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_STORAGE = 'whitenoise.storage.CompressedStaticFilesStorage'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# ============================================================
# DOCUMENTATION SWAGGER
# ============================================================

SWAGGER_SETTINGS = {

    # Informations générales de l'API
    "DEFAULT_INFO": "backend.swagger.api_info",

    # Désactivation de l'authentification par session
    "USE_SESSION_AUTH": False,

    # Authentification JWT Bearer
    "SECURITY_DEFINITIONS": {

        "Bearer": {

            "type": "apiKey",

            "name": "Authorization",

            "in": "header",

        },

    },

}




# ============================================================
# AUTHENTIFICATION
# ============================================================

AUTH_USER_MODEL = "userauths.User"

AUTHENTICATION_BACKENDS = [
    "userauths.auth_backend.EmailPhoneUsernameAuthenticationBackend",
]

# SIMPLE_JWT = {
#     'ACCESS_TOKEN_LIFETIME': timedelta(minutes=120),
#     'REFRESH_TOKEN_LIFETIME': timedelta(days=1),
#     'ROTATE_REFRESH_TOKENS': True,
#     'BLACKLIST_AFTER_ROTATION': True,
#     'UPDATE_LAST_LOGIN': False,
#     'AUTH_HEADER_TYPES': ('Bearer',),
#     'AUTH_HEADER_NAME': 'HTTP_AUTHORIZATION',
#     'USER_ID_FIELD': 'id',
#     'USER_ID_CLAIM': 'user_id',
#     'USER_AUTHENTICATION_RULE': 'rest_framework_simplejwt.authentication.default_user_authentication_rule',
#     'AUTH_TOKEN_CLASSES': ('rest_framework_simplejwt.tokens.AccessToken',),
#     'TOKEN_TYPE_CLAIM': 'token_type',
#     'TOKEN_USER_CLASS': 'rest_framework_simplejwt.models.TokenUser',
#     'JTI_CLAIM': 'jti',
# }


# SIMPLE_JWT = {
#     'ACCESS_TOKEN_LIFETIME': timedelta(minutes=120),
#     'REFRESH_TOKEN_LIFETIME': timedelta(days=1),
#     'ROTATE_REFRESH_TOKENS': True,
#     'BLACKLIST_AFTER_ROTATION': True,
#     'AUTH_HEADER_TYPES': ('Bearer',),
#     'AUTH_HEADER_NAME': 'HTTP_AUTHORIZATION',
#     'USER_ID_FIELD': 'id',
#     'USER_ID_CLAIM': 'user_id',
# }

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=2),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),

    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "AUTH_HEADER_NAME": "HTTP_AUTHORIZATION",
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
    "TOKEN_REFRESH_SERIALIZER": ("backend.jwt_serializers.SecureTokenRefreshSerializer"),
}


# ============================================================
# CORS — FRONTEND STAFF ET PUBLIC
# ============================================================

CORS_ALLOW_ALL_ORIGINS = False

CORS_ALLOWED_ORIGINS = config(
    "CORS_ALLOWED_ORIGINS",
    default="",
    cast=Csv(),
)

CORS_ALLOW_CREDENTIALS = config(
    "CORS_ALLOW_CREDENTIALS",
    default=False,
    cast=bool,
)

CORS_ALLOW_METHODS = list(default_methods)

CORS_ALLOW_HEADERS = list(default_headers) + [
    "content-disposition",
]

CORS_EXPOSE_HEADERS = [
    "Content-Disposition",
]


# ============================================================
# CSRF
# ============================================================

CSRF_TRUSTED_ORIGINS = config(
    "CSRF_TRUSTED_ORIGINS",
    default="",
    cast=Csv(),
)

# CORS_ALLOWED_ORIGINS = config(
#     "CORS_ALLOWED_ORIGINS",
#     default=(
#         "http://localhost:4200,"
#         "http://127.0.0.1:4200,"
#         "https://rio-gold.com,"
#         "https://www.rio-gold.com,"
#         "https://admin.rio-gold.com,"
#         "https://api.rio-gold.com"
#     ),
#     cast=Csv(),
# )




# --- Email ---
EMAIL_BACKEND = config('EMAIL_BACKEND', default='django.core.mail.backends.smtp.EmailBackend')
EMAIL_HOST = config('EMAIL_HOST')
EMAIL_PORT = config('EMAIL_PORT', cast=int)
EMAIL_HOST_USER = config('EMAIL_HOST_USER')
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD')
EMAIL_USE_TLS = config('EMAIL_USE_TLS', cast=bool)
EMAIL_USE_SSL = config('EMAIL_USE_SSL', default=False, cast=bool)
# EMAIL_TIMEOUT = config('EMAIL_TIMEOUT', default=20, cast=int)
# DEFAULT_FROM_EMAIL = config('DEFAULT_FROM_EMAIL', default=f"Rio Gold <{EMAIL_HOST_USER}>")
EMAIL_TIMEOUT = config("EMAIL_TIMEOUT",default=20,cast=int,)

# ============================================================
# FRONTEND STAFF ET PUBLIC
# ============================================================

FRONTEND_PUBLIC_URL = config(
    "FRONTEND_PUBLIC_URL",
    default="https://rio-gold.com",
).rstrip("/")

FRONTEND_STAFF_URL = config(
    "FRONTEND_STAFF_URL",
    default="https://staff.rio-gold.com",
).rstrip("/")


# ============================================================
# COMPATIBILITE AVEC LE CODE EXISTANT
# ============================================================

FRONTEND_URL = config(
    "FRONTEND_URL",
    default=FRONTEND_PUBLIC_URL,
)

FRONTEND_BASE_URL = config(
    "FRONTEND_BASE_URL",
    default=FRONTEND_PUBLIC_URL,
)

SITE_URL = config(
    "SITE_URL",
    default=FRONTEND_PUBLIC_URL,
)


DEFAULT_FROM_EMAIL = config(
    "DEFAULT_FROM_EMAIL",
    default="Rio Gold <no-reply@rio-gold.com>",
)

EMAIL_TOKEN_EXPIRATION = config(
    "EMAIL_TOKEN_EXPIRATION",
    default=86400,
    cast=int,
)

# ============================================================
# SECURITE HTTPS
# ============================================================

SECURE_SSL_REDIRECT = config(
    "SECURE_SSL_REDIRECT",
    default=False,
    cast=bool,
)

TRUST_HTTPS_PROXY = config(
    "TRUST_HTTPS_PROXY",
    default=False,
    cast=bool,
)

if TRUST_HTTPS_PROXY:
    SECURE_PROXY_SSL_HEADER = (
        "HTTP_X_FORWARDED_PROTO",
        "https",
    )

USE_X_FORWARDED_HOST = False

SECURE_CONTENT_TYPE_NOSNIFF = True

X_FRAME_OPTIONS = "DENY"

SECURE_REFERRER_POLICY = "same-origin"


# ============================================================
# COOKIES ET SESSIONS DJANGO
# ============================================================

SESSION_COOKIE_SECURE = config(
    "SESSION_COOKIE_SECURE",
    default=False,
    cast=bool,
)

SESSION_COOKIE_HTTPONLY = True

SESSION_COOKIE_SAMESITE = "Lax"

SESSION_COOKIE_DOMAIN = None

SESSION_COOKIE_AGE = config(
    "SESSION_COOKIE_AGE",
    default=1800,
    cast=int,
)

SESSION_EXPIRE_AT_BROWSER_CLOSE = True

SESSION_SAVE_EVERY_REQUEST = False


# ============================================================
# COOKIE CSRF
# ============================================================

CSRF_COOKIE_SECURE = config(
    "CSRF_COOKIE_SECURE",
    default=False,
    cast=bool,
)

CSRF_COOKIE_SAMESITE = "Lax"

CSRF_COOKIE_DOMAIN = None


# ============================================================
# HSTS
# ============================================================

SECURE_HSTS_SECONDS = config(
    "SECURE_HSTS_SECONDS",
    default=0,
    cast=int,
)

SECURE_HSTS_INCLUDE_SUBDOMAINS = False

SECURE_HSTS_PRELOAD = False

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"mailer": {"handlers": ["console"], "level": "INFO", "propagate": False}},
}


COMPTE_DEPOT_RETRAIT_MINIMUM = 5
COMPTE_DEPOT_RETRAIT_MULTIPLE = 5
COMPTE_DEPOT_DEPOT_MINIMUM = 5000

# logo
RIO_LOGO_DIR = os.path.join(MEDIA_ROOT, "logo")

WAVE_WEBHOOK_SECRET = config(
    "WAVE_WEBHOOK_SECRET",
    default="",
)

# ============================================================
# SIGNATURE CRYPTOGRAPHIQUE DES FACTURES
# ============================================================

FACTURE_SIGNING_KEY = config(
    "FACTURE_SIGNING_KEY",
    default="",
)


# ============================================================
# E-COMMERCE — DURÉE DE RÉSERVATION DU STOCK
# ============================================================
ECOMMERCE_RESERVATION_DURATION_MINUTES = 30