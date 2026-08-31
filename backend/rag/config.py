"""RAG 模块配置：从 backend/.env 读取向量库 / Embedding 相关配置。

不依赖 Django，纯 Python 可直接运行。
"""
from pathlib import Path

import environ

# rag/ 的上一级即 backend/
BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    EMBEDDING_MODEL=(str, 'BAAI/bge-large-zh-v1.5'),
    CHROMA_PERSIST_DIR=(str, './chroma_data'),
    CHROMA_COLLECTION_NAME=(str, 'legal_docs'),
)
environ.Env.read_env(BASE_DIR / '.env')

# 向量库持久化目录（.env 中为相对 backend 的路径时自动拼接）
_persist = env('CHROMA_PERSIST_DIR')
CHROMA_PERSIST_DIR = (
    str(BASE_DIR / _persist) if not Path(_persist).is_absolute() else _persist
)
CHROMA_COLLECTION_NAME = env('CHROMA_COLLECTION_NAME')

# Embedding 模型（本地 sentence-transformers 中文向量模型）
EMBEDDING_MODEL = env('EMBEDDING_MODEL')
