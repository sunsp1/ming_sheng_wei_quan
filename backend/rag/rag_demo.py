"""RAG 测试脚本：直接运行即可测试「向量化 + 检索」效果。

    python rag/rag_demo.py                 # 先补向量化未入库片段，再跑预设问题检索
    python rag/rag_demo.py --no-embed      # 跳过向量化，只测试检索
    python rag/rag_demo.py --top-k 5       # 调整返回条数
    python rag/rag_demo.py --query "我的问题"  # 自定义查询
    python rag/rag_demo.py --category consume  # 按分类过滤检索
"""
import argparse
import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django  # noqa: E402

django.setup()

from rag.retriever import rag_query  # noqa: E402

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

# 预设的测试纠纷问题（覆盖已入库的 demo / 12348 / 12315 数据）
DEFAULT_QUERIES = [
    '公司把我辞退了，经济补偿应该给几个月工资',
    '网上买东西遇到虚假宣传，能要求三倍赔偿吗',
    '业主不想交物业费，物业起诉我怎么办',
    '工伤后公司不赔钱，可以申请法律援助吗',
]


def run_embed():
    """先执行向量化（增量，只处理未入库片段）。"""
    from rag.embed_docs import embed_fragments

    handled, added, skipped = embed_fragments()
    print(f'\n[向量化] 处理 {handled} 条，写入 {added} 条，跳过已存在 {skipped} 条\n')
    return added > 0 or handled > 0


def run_search(query, top_k, metadata_filter=None):
    """执行一次检索并打印结果。"""
    print('=' * 70)
    print(f'查询: {query}')
    print('-' * 70)
    result = rag_query(query, top_k=top_k, metadata_filter=metadata_filter)
    if not result['results']:
        print('（无检索结果，请先运行 python rag/rag_demo.py --embed 向量化）')
        return
    for i, item in enumerate(result['results'], 1):
        print(f'[{i}] 相似度 {item["score"]:.4f} | {item["title"]}'
              f' | {item["fragment_type"]}')
        print(f'    片段ID: {item["fragment_id"]}')
        print(f'    {item["content"][:120]}...')
    print('\n[RAG 参考上下文片段]')
    print(result['context'][:500])
    print()


def main():
    parser = argparse.ArgumentParser(description='RAG 向量化 + 检索测试')
    parser.add_argument('--no-embed', action='store_true',
                        help='跳过向量化步骤，只测检索')
    parser.add_argument('--top-k', type=int, default=3, help='返回条数（默认 3）')
    parser.add_argument('--query', default=None, help='自定义单条查询')
    parser.add_argument('--category', default=None,
                        help='按分类过滤，如 labor / consume / property')
    args = parser.parse_args()

    if not args.no_embed:
        run_embed()

    queries = [args.query] if args.query else DEFAULT_QUERIES
    for q in queries:
        run_search(q, args.top_k, metadata_filter=(
            {'category': args.category} if args.category else None))


if __name__ == '__main__':
    main()
