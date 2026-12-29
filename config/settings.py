from pathlib import Path
from datetime import timedelta
from decouple import config

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = config('SECRET_KEY', default='django-insecure-change-me')
DEBUG = config('DEBUG', default=True, cast=bool)
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='*').split(',')

INSTALLED_APPS = [
    'daphne',
    'django.contrib.admin','django.contrib.auth','django.contrib.contenttypes',
    'django.contrib.sessions','django.contrib.messages','django.contrib.staticfiles',
    'rest_framework','rest_framework_simplejwt','rest_framework_simplejwt.token_blacklist','corsheaders',
    'channels',
    'apps.accounts','apps.clinics','apps.services','apps.customers',
    'apps.appointments','apps.contracts','apps.attendance','apps.salary','apps.chat','apps.kpi',
    'apps.integrations','apps.inventory','apps.support','apps.charts','apps.audit','apps.cauhinh','apps.quyen','apps.duyet',
    'apps.marketing','apps.inbox',
]
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware','corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware','django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware','django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware','django.middleware.clickjacking.XFrameOptionsMiddleware',
    'apps.accounts.scoping.ActiveClinicMiddleware',
]
ROOT_URLCONF = 'config.urls'
TEMPLATES = [{'BACKEND':'django.template.backends.django.DjangoTemplates','DIRS':[BASE_DIR/'templates'],'APP_DIRS':True,'OPTIONS':{'context_processors':['django.template.context_processors.debug','django.template.context_processors.request','django.contrib.auth.context_processors.auth','django.contrib.messages.context_processors.messages']}}]
WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db' / 'crm.sqlite3'}}

REDIS_URL = config('REDIS_URL', default='redis://localhost:6379/0')
CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels.layers.InMemoryChannelLayer',
    }
}

AUTH_PASSWORD_VALIDATORS = [{'NAME':'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},{'NAME':'django.contrib.auth.password_validation.MinimumLengthValidator'},{'NAME':'django.contrib.auth.password_validation.CommonPasswordValidator'},{'NAME':'django.contrib.auth.password_validation.NumericPasswordValidator'}]
LANGUAGE_CODE='vi'; TIME_ZONE='Asia/Ho_Chi_Minh'; USE_I18N=True; USE_TZ=True
STATIC_URL='/static/'; STATIC_ROOT=BASE_DIR/'staticfiles'
MEDIA_URL='/media/'; MEDIA_ROOT=BASE_DIR/'media'
# File tai len chi mo duoc bang link co han (config/media.py)
STORAGES={'default':{'BACKEND':'config.media.SignedStorage'},'staticfiles':{'BACKEND':'django.contrib.staticfiles.storage.StaticFilesStorage'}}

# Gioi han upload file (video chat) - 50MB. Tam thoi cho local/demo; production se chuyen S3.
DATA_UPLOAD_MAX_MEMORY_SIZE = 52428800
FILE_UPLOAD_MAX_MEMORY_SIZE = 52428800
DEFAULT_AUTO_FIELD='django.db.models.BigAutoField'
AUTH_USER_MODEL='accounts.User'
REST_FRAMEWORK={'DEFAULT_AUTHENTICATION_CLASSES':('apps.accounts.security.SessionJWTAuthentication',),'DEFAULT_PERMISSION_CLASSES':('rest_framework.permissions.IsAuthenticated',),'DEFAULT_PAGINATION_CLASS':'rest_framework.pagination.PageNumberPagination','PAGE_SIZE':20}
SIMPLE_JWT={'ACCESS_TOKEN_LIFETIME':timedelta(minutes=config('ACCESS_TOKEN_LIFETIME_MINUTES',default=60,cast=int)),'REFRESH_TOKEN_LIFETIME':timedelta(days=config('REFRESH_TOKEN_LIFETIME_DAYS',default=7,cast=int)),'ROTATE_REFRESH_TOKENS':True,'BLACKLIST_AFTER_ROTATION':True,'UPDATE_LAST_LOGIN':True,'ALGORITHM':'HS256','AUTH_HEADER_TYPES':('Bearer',),'USER_ID_FIELD':'id','USER_ID_CLAIM':'user_id','TOKEN_OBTAIN_SERIALIZER':'apps.accounts.serializers.CustomTokenObtainPairSerializer'}
CORS_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5173",
]
CORS_ALLOW_CREDENTIALS=True
from corsheaders.defaults import default_headers as _cors_default_headers
CORS_ALLOW_HEADERS = list(_cors_default_headers) + ['x-active-clinic']

# Zalo OA
ZALO_APP_ID=config('ZALO_APP_ID',default='')
ZALO_APP_SECRET=config('ZALO_APP_SECRET',default='')
FRONTEND_URL=config('FRONTEND_URL',default='http://localhost:3000')

# Hop thu gui ma quen mat khau. Dien trong file .env, khong ghi o day
EMAIL_HOST=config('EMAIL_HOST',default='smtp.gmail.com')
EMAIL_PORT=config('EMAIL_PORT',default=587,cast=int)
EMAIL_USE_TLS=config('EMAIL_USE_TLS',default=True,cast=bool)
EMAIL_HOST_USER=config('EMAIL_HOST_USER',default='')
EMAIL_HOST_PASSWORD=config('EMAIL_HOST_PASSWORD',default='')
EMAIL_TIMEOUT=15
DEFAULT_FROM_EMAIL=config('DEFAULT_FROM_EMAIL',default=EMAIL_HOST_USER)
