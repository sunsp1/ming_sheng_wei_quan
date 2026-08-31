"""向量检索 + RAG 查询函数封装。

只依赖 ChromaDB 持久化文件与本地 Embedding 模型，不依赖 Django / MySQL。
输入用户纠纷问题，返回 topN 相关法律文档片段与拼接好的参考上下文。

用法：
    from rag.retriever import rag_query, search

    result = rag_query('公司拖欠工资怎么赔偿', top_k=3)
    print(result['context'])          # 拼接后的参考上下文
    for item in result['results']:    # 逐条结果
        print(item['title'], item['score'], item['content'][:50])
"""
import logging
import os

# 模型已本地缓存，禁止联网检查（huggingface.co 不可直连，使用镜像下载后离线加载）
os.environ.setdefault('HF_HUB_OFFLINE', '1')
os.environ.setdefault('TRANSFORMERS_OFFLINE', '1')

from langchain_chroma import Chroma  # noqa: E402
from langchain_huggingface import HuggingFaceEmbeddings  # noqa: E402

from rag.config import CHROMA_COLLECTION_NAME, CHROMA_PERSIST_DIR, EMBEDDING_MODEL

logger = logging.getLogger(__name__)

# 模块级单例，重复调用复用同一个向量库连接与模型
_vectorstore = None


def build_embeddings():
    """构建本地中文向量模型。"""
    return HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL,
        encode_kwargs={'normalize_embeddings': True},
    )


def build_vectorstore():
    """构建/加载 Chroma 向量库（单例复用）。"""
    global _vectorstore
    if _vectorstore is None:
        _vectorstore = Chroma(
            collection_name=CHROMA_COLLECTION_NAME,
            persist_directory=CHROMA_PERSIST_DIR,
            embedding_function=build_embeddings(),
            collection_metadata={'hnsw:space': 'cosine'},
        )
    return _vectorstore


def _parse_result(doc, distance):
    """距离 → 相似度分数（余弦：1 - distance，越大越相关）。"""
    score = round(1.0 - distance, 4)
    return {
        'fragment_id': doc.metadata.get('fragment_id'),
        'title': doc.metadata.get('title', ''),
        'category': doc.metadata.get('category', ''),
        'fragment_type': doc.metadata.get('fragment_type', ''),
        'score': score,
        'content': doc.page_content,
    }


def search(query, top_k=4, metadata_filter=None):
    """向量相似度检索，返回按相关度降序的结果列表。

    :param query:            用户纠纷问题
    :param top_k:            返回条数
    :param metadata_filter:  Chroma 元数据过滤，如 {'category': 'labor'}
    """
    vectorstore = build_vectorstore()

    filter_kwargs = {'filter': metadata_filter} if metadata_filter else {}
    hits = vectorstore.similarity_search_with_score(
        query, k=top_k, **filter_kwargs,
    )
    results = [_parse_result(doc, score) for doc, score in hits]
    # cosine 距离越小越相似 → 已转分数，按分数降序
    results.sort(key=lambda r: r['score'], reverse=True)
    return results


def rag_query(query, top_k=4, metadata_filter=None):
    """RAG 查询入口：输入 query，返回检索到的参考上下文。

    返回 dict：
    - query:   原始问题
    - context: 拼接后的参考上下文（按相关度排序，供后续 LLM 使用）
    - results: 逐条检索结果（含标题/分类/相似度/内容）
    """
    results = search(query, top_k=top_k, metadata_filter=metadata_filter)
    context = '\n\n'.join(
        f"[{r['title']} | 相似度 {r['score']}]\n{r['content']}"
        for r in results
    )
    return {'query': query, 'context': context, 'results': results}


if __name__ == '__main__':
    # 简单自测：python rag/retriever.py
    logging.basicConfig(level=logging.INFO)
    import json

    demo_query = '公司拖欠工资，经济补偿怎么算'
    result = rag_query(demo_query, top_k=3)
    print(json.dumps({'query': result['query'], 'context': result['context']},
                     ensure_ascii=False, indent=2))
