"""Agent 模块配置：从 backend/.env 读取大模型相关配置。"""
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    LLM_BASE_URL=(str, ''),
    LLM_API_KEY=(str, ''),
    LLM_MODEL=(str, 'deepseek-chat'),
    LLM_TEMPERATURE=(float, 0.3),
)
environ.Env.read_env(BASE_DIR / '.env')

LLM_BASE_URL = env('LLM_BASE_URL')
LLM_API_KEY = env('LLM_API_KEY')
LLM_MODEL = env('LLM_MODEL')
LLM_TEMPERATURE = env('LLM_TEMPERATURE')
