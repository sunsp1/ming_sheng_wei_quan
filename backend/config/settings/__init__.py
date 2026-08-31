"""settings 包：根据 DJANGO_ENV 环境变量选择配置模块。"""
import os

from django.core.exceptions import ImproperlyConfigured

DJANGO_ENV = os.environ.get('DJANGO_ENV', 'development')

if DJANGO_ENV == 'development':
    from .development import *  # noqa: F401, F403
elif DJANGO_ENV == 'production':
    from .production import *  # noqa: F401, F403
else:
    raise ImproperlyConfigured(f'未知的 DJANGO_ENV: {DJANGO_ENV}')
