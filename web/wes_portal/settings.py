from pathlib import Path
import os


BASE_DIR = Path(__file__).resolve().parent.parent
WES_PORTAL_DIST_DIR = Path(
    os.environ.get("WES_PORTAL_DIST_DIR", BASE_DIR / "frontend-react" / "dist")
)
SECRET_KEY = os.environ.get("WES_WEB_SECRET_KEY", "dev-only-change-before-deployment")
DEBUG = os.environ.get("WES_WEB_DEBUG", "true").lower() == "true"
ALLOWED_HOSTS = [item for item in os.environ.get("WES_WEB_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if item]
CSRF_TRUSTED_ORIGINS = [
    item for item in os.environ.get(
        "WES_WEB_CSRF_TRUSTED_ORIGINS",
        "http://127.0.0.1:28080,http://localhost:28080",
    ).split(",") if item
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "wes_portal.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [WES_PORTAL_DIST_DIR, BASE_DIR / "frontend"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "wes_portal.wsgi.application"

db_engine = os.environ.get("WES_DB_ENGINE", "sqlite").lower()
if db_engine == "mysql":
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.environ["WES_DB_NAME"],
        "USER": os.environ["WES_DB_USER"],
        "PASSWORD": os.environ["WES_DB_PASSWORD"],
        "HOST": os.environ.get("WES_DB_HOST", "127.0.0.1"),
        "PORT": os.environ.get("WES_DB_PORT", "3306"),
        "OPTIONS": {"charset": "utf8mb4"},
    }}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_PASSWORD_VALIDATORS = [] if DEBUG else [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "frontend" / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/protected-media/"
MEDIA_ROOT = Path(os.environ.get("WES_MEDIA_ROOT", BASE_DIR / "media"))
WES_PROJECT_ROOT = Path(os.environ.get("WES_PROJECT_ROOT", BASE_DIR / "managed_projects"))
WES_ENFORCE_PROJECT_FILESYSTEM = (
    os.environ.get("WES_ENFORCE_PROJECT_FILESYSTEM", "false").lower() == "true"
)
WES_ALLOWED_DATA_ROOTS = [
    item.strip() for item in os.environ.get("WES_ALLOWED_DATA_ROOTS", "").split(":")
    if item.strip()
]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
FILE_UPLOAD_PERMISSIONS = 0o640
DATA_UPLOAD_MAX_MEMORY_SIZE = 20 * 1024 * 1024
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
X_FRAME_OPTIONS = "SAMEORIGIN"
WES_AGENT_BOOTSTRAP_TOKEN = os.environ.get("WES_AGENT_BOOTSTRAP_TOKEN", "")
WES_ARTIFACT_URL_TTL_SECONDS = int(os.environ.get("WES_ARTIFACT_URL_TTL_SECONDS", "600"))
