"""config 包：导入 celery app，保证 `celery -A config` 能加载。"""
from .celery import app as celery_app

__all__ = ('celery_app',)
