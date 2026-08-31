"""开发环境配置。"""
from .base import *  # noqa: F401, F403

DEBUG = True

# 开发环境放开跨域，便于前端本地调试
CORS_ALLOW_ALL_ORIGINS = True
