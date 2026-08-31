"""文档向量化：读取爬虫产出的法律长文本片段，写入 ChromaDB 向量库。

增量机制（避免重复向量化）：
1. 只处理 law_text_fragment 中 is_vectorized=False 的片段
2. 向量库中已存在的 fragment_id 会被跳过（幂等，防止库/表标记不一致）
3. 向量化成功后把该片段标记为 is_vectorized=True

运行方式（在 backend/ 目录下）：
    python rag/embed_docs.py              # 全量：处理所有未向量化片段
    python rag/embed_docs.py --limit 10   # 调试：只处理前 10 条
    python rag/embed_docs.py --reset      # 重置：把全部片段标记为未向量化后重新入库

说明：本脚本通过 Django ORM 读取爬虫入库的片段（仅用 ORM，不涉及视图/接口）。
"""
import argparse
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# 保证从 backend/ 下直接运行时可导入项目包
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 初始化 Django（读取 apps.core.models 需要）
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django  # noqa: E402

django.setup()

from langchain_core.documents import Document  # noqa: E402
from langchain_huggingface import HuggingFaceEmbeddings  # noqa: E402
from langchain_chroma import Chroma  # noqa: E402

from rag.config import (  # noqa: E402
    CHROMA_COLLECTION_NAME,
    CHROMA_PERSIST_DIR,
    EMBEDDING_MODEL,
)

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)


def build_embeddings():
    """构建本地中文向量模型（bge 系列）。"""
    return HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL,
        encode_kwargs={'normalize_embeddings': True},
    )


def build_vectorstore():
    """构建/加载 Chroma 向量库（自动持久化到 CHROMA_PERSIST_DIR）。"""
    return Chroma(
        collection_name=CHROMA_COLLECTION_NAME,
        persist_directory=CHROMA_PERSIST_DIR,
        embedding_function=build_embeddings(),
        collection_metadata={'hnsw:space': 'cosine'},  # 余弦距离，分数更直观
    )


def load_pending_fragments(limit=None):
    """读取未向量化的文本片段（is_vectorized=False）。"""
    from apps.core.models import LawTextFragment

    qs = LawTextFragment.objects.select_related('law_knowledge').filter(
        is_vectorized=False,
    ).order_by('id')
    if limit:
        qs = qs[:limit]
    return list(qs)


def build_documents(fragments):
    """片段 → LangChain Document（fragment_id 作为向量库文档 id）。"""
    docs = []
    for frag in fragments:
        knowledge = frag.law_knowledge
        docs.append(Document(
            page_content=frag.content,
            id=str(frag.id),
            metadata={
                'fragment_id': str(frag.id),
                'fragment_type': frag.fragment_type,
                'knowledge_id': knowledge.id,
                'title': knowledge.title,
                'category': knowledge.category,
            },
        ))
    return docs


def embed_fragments(limit=None):
    """执行向量化，返回 (处理条数, 实际写入条数, 跳过条数)。"""
    from apps.core.models import LawTextFragment

    fragments = load_pending_fragments(limit)
    if not fragments:
        logger.info('没有未向量化的片段，无需处理')
        return 0, 0, 0

    vectorstore = build_vectorstore()
    docs = build_documents(fragments)

    # 增量幂等：过滤掉向量库中已存在的 id
    new_ids = [d.id for d in docs]
    existing_ids = set(vectorstore.get(ids=new_ids)['ids'])
    to_add = [d for d in docs if d.id not in existing_ids]
    skipped = len(new_ids) - len(to_add)

    if to_add:
        # add_documents 携带 id，重复运行同 id 会被 Chroma 覆盖（幂等）
        vectorstore.add_documents(to_add, ids=[d.id for d in to_add])
        logger.info('写入向量库 %d 条', len(to_add))

    # 全部标记为已向量化（含已存在跳过的）
    now = datetime.now(timezone.utc)
    updated = LawTextFragment.objects.filter(
        id__in=[int(d.id) for d in docs],
    ).update(is_vectorized=True, vectorized_at=now)

    logger.info('完成：读取 %d 条，写入 %d 条，跳过已存在 %d 条，标记 %d 条',
                len(fragments), len(to_add), skipped, updated)
    return len(fragments), len(to_add), skipped


def reset_vectorized_flags():
    """调试用：把全部片段标记为未向量化，重新入库。"""
    from apps.core.models import LawTextFragment

    n = LawTextFragment.objects.update(is_vectorized=False, vectorized_at=None)
    logger.info('已重置 %d 条片段的向量化标记', n)


def main():
    parser = argparse.ArgumentParser(description='法律文本片段向量化入库')
    parser.add_argument('--limit', type=int, default=None,
                        help='最多处理前 N 条（默认全部）')
    parser.add_argument('--reset', action='store_true',
                        help='先重置全部片段为未向量化，再重新入库')
    args = parser.parse_args()

    if args.reset:
        reset_vectorized_flags()

    handled, added, skipped = embed_fragments(limit=args.limit)
    print(f'[结果] 处理 {handled} 条，写入向量库 {added} 条，跳过已存在 {skipped} 条')
    print(f'[提示] 向量库目录: {CHROMA_PERSIST_DIR}')


if __name__ == '__main__':
    main()
