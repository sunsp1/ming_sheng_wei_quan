"""公共配置，所有环境共用。配置值统一从 backend/.env 读取。"""
from datetime import timedelta
from pathlib import Path

import environ

# 项目根目录（backend/）
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# ================= 读取 .env =================
env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ['127.0.0.1', 'localhost']),
    CORS_ALLOWED_ORIGINS=(list, []),
)
environ.Env.read_env(BASE_DIR / '.env')

# ================= Django 核心 =================
SECRET_KEY = env('SECRET_KEY')
DEBUG = env('DEBUG')
ALLOWED_HOSTS = env('ALLOWED_HOSTS')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # 第三方
    'rest_framework',
    'corsheaders',
    # 业务应用
    'apps.core.apps.CoreConfig',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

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

WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

# ================= 数据库 MySQL =================
DATABASES = {
    'default': {
        'ENGINE': env('DB_ENGINE', default='django.db.backends.mysql'),
        'NAME': env('DB_NAME'),
        'USER': env('DB_USER'),
        'PASSWORD': env('DB_PASSWORD'),
        'HOST': env('DB_HOST', default='127.0.0.1'),
        'PORT': env('DB_PORT', default='3306'),
        'OPTIONS': {'charset': 'utf8mb4'},
    }
}

# ================= 缓存（Redis / 本地） =================
# CACHE_BACKEND=redis 时使用 Redis（需本机 Redis 服务可用）；
# CACHE_BACKEND=locmem 时使用进程内内存缓存（开发兜底，重启失效）。
REDIS_URL = (
    f"redis://:{env('REDIS_PASSWORD', default='')}"
    f"@{env('REDIS_HOST', default='127.0.0.1')}:{env('REDIS_PORT', default='6379')}"
    f"/{env('REDIS_DB', default='0')}"
)

if env('CACHE_BACKEND', default='locmem') == 'redis':
    CACHES = {
        'default': {
            'BACKEND': 'django_redis.cache.RedisCache',
            'LOCATION': REDIS_URL,
            'OPTIONS': {
                'CLIENT_CLASS': 'django_redis.client.DefaultClient',
            },
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'local-dev-cache',
        }
    }

# ================= Celery（Redis 消息队列） =================
# 消息代理复用 Redis：broker 用 db 0，任务结果单独用 db 1，避免相互干扰
CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = (
    f"redis://:{env('REDIS_PASSWORD', default='')}"
    f"@{env('REDIS_HOST', default='127.0.0.1')}:{env('REDIS_PORT', default='6379')}"
    f"/1"
)

# 序列化：任务参数/结果统一 JSON（与跨语言、调试友好）
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_ACCEPT_CONTENT = ['json']

# 时区与缓存：定时任务按 Asia/Shanghai 计算
CELERY_TIMEZONE = 'Asia/Shanghai'
CELERY_ENABLE_UTC = True

# 任务行为
CELERY_TASK_ACKS_LATE = True          # 任务失败自动重试/交给下一个 worker
CELERY_TASK_IGNORE_RESULT = False     # 保存任务结果，便于验证
CELERY_TASK_TRACK_STARTED = True      # 记录任务 start 状态
CELERY_TASK_TIME_LIMIT = 60 * 30      # 单任务硬超时 30 分钟（AI 耗时任务预留）
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True  # worker 启动时 Redis 未就绪可重试

# 定时任务注册表（爬虫定时 / 文档向量化等后续在此登记）
CELERY_BEAT_SCHEDULE = {}

# ================= DRF =================
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        # 自定义 JWT 认证：基于独立表 UserInfo（非 Django auth.User）
        'apps.core.authentication.UserInfoJWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'anon': '60/hour',      # 匿名全局限流（按 IP）
        'user': '600/hour',     # 登录用户全局限流（按用户）
        'login': '10/hour',     # 登录接口限流
        'register': '5/hour',   # 注册接口限流
    },
}

# ================= SimpleJWT =================
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=30),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': False,
    'BLACKLIST_AFTER_ROTATION': False,
    'AUTH_HEADER_TYPES': ('Bearer',),
    # 独立表 UserInfo，主键为 id
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
}

# ================= CORS =================
CORS_ALLOWED_ORIGINS = env('CORS_ALLOWED_ORIGINS')

# ================= 国际化 =================
LANGUAGE_CODE = 'zh-hans'
TIME_ZONE = 'Asia/Shanghai'
USE_I18N = True
USE_TZ = True

# ================= 静态 / 媒体 =================
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'static'
MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

# ================= 日志 =================
LOG_LEVEL = env('LOG_LEVEL', default='INFO')
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {'class': 'logging.StreamHandler'},
    },
    'root': {'handlers': ['console'], 'level': LOG_LEVEL},
}

# ================= LLM / RAG 配置（后续 RAG 开发使用） =================
LLM_BASE_URL = env('LLM_BASE_URL', default='')
LLM_API_KEY = env('LLM_API_KEY', default='')
LLM_MODEL = env('LLM_MODEL', default='')
LLM_TEMPERATURE = env.float('LLM_TEMPERATURE', default=0.3)

EMBEDDING_MODEL = env('EMBEDDING_MODEL', default='BAAI/bge-large-zh-v1.5')

CHROMA_PERSIST_DIR = env('CHROMA_PERSIST_DIR', default=str(BASE_DIR / 'chroma_data'))
CHROMA_COLLECTION_NAME = env('CHROMA_COLLECTION_NAME', default='legal_docs')

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
