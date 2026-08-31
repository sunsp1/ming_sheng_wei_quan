"""Celery 应用配置：消息队列走 Redis。

启动入口（manage.py 同目录下执行）：
    # 异步任务执行器
    celery -A config worker -l info -P solo     # Windows 必须用 solo/threads 池

    # 定时任务调度器（爬虫定时、周期任务等后续在此登记）
    celery -A config beat -l info

    # worker + beat 一起跑（开发调试方便）
    celery -A config worker -B -l info -P solo

说明：
- 任务统一放在各 app 的 tasks.py，或 apps/core/tasks.py（全局任务）
- 定时任务在此文件的 beat_schedule 中注册，或安装 django-celery-beat 后走数据库管理
"""
import os

import django

from celery import Celery

# Django 设置模块：与其他进程（manage.py）保持一致
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
# 初始化 Django（worker 进程中需要访问 ORM，如 Agent 任务更新维权记录）
django.setup()

app = Celery('legal_aid')

# 从 Django settings 读取 CELERY_* 前缀配置（namespace='CELERY'）
app.config_from_object('django.conf:settings', namespace='CELERY')

# 自动发现各 app 的 tasks.py，保证 @app.task 被注册
app.autodiscover_tasks()


@app.task(bind=True)
def debug_task(self):
    """Celery 自带探活任务：确认 worker 网络可用。"""
    print(f'Request: {self.request!r}')
