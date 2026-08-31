"""批量爬取中国法律服务网（12348）各分类法律案例入库，作为 RAG 知识库数据源。

每个分类按关键词依次抓取，直到入库达到指定数量（默认 30 条）；
跨关键词按标题去重（save_parsed_record 内部 update_or_create）。

用法（在 backend/ 目录下）：
    .. /venv/Scripts/python.exe scripts/crawl_12348_all.py [--limit-per-category 30]
"""
import argparse
import logging
import os
import sys

# 让脚本可在 backend/ 任意位置运行
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django  # noqa: E402

django.setup()

from crawlers.spider_12348 import Law12348Spider  # noqa: E402

logger = logging.getLogger(__name__)

# 各分类搜索关键词（按优先级排列，命中不足时自动用下一个补齐）
CATEGORY_KEYWORDS = {
    '劳动纠纷': ['劳动纠纷', '经济补偿', '工伤赔偿'],
    '消费维权': ['消费欺诈', '退一赔三', '虚假宣传'],
    '物业服务': ['物业服务合同纠纷', '物业费'],
    '婚姻家庭': ['离婚纠纷', '抚养权', '彩礼返还'],
    '交通事故': ['交通事故赔偿', '交强险'],
    '社保公积金': ['社会保险纠纷', '养老保险'],
}


def main():
    parser = argparse.ArgumentParser(description='批量爬取 12348 法律案例入库')
    parser.add_argument('--limit-per-category', type=int, default=30,
                        help='每个分类入库条数上限（默认 30）')
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')

    spider = Law12348Spider()
    grand = {'created': 0, 'updated': 0, 'fragments': 0}
    summary = []

    for cat, keywords in CATEGORY_KEYWORDS.items():
        cat_docs = 0          # 该分类累计处理文档数（含更新）
        cat_created = 0       # 该分类新增文档数
        for kw in keywords:
            if cat_docs >= args.limit_per_category:
                break
            need = args.limit_per_category - cat_docs
            logger.info('=== [%s] 关键词「%s」开始抓取（还需 %d 条）===', cat, kw, need)
            r = spider.run(keywords=kw, limit=need)
            got = r['created'] + r['updated']
            cat_docs += got
            cat_created += r['created']
            grand['created'] += r['created']
            grand['updated'] += r['updated']
            grand['fragments'] += r['fragments']
            logger.info('=== [%s] 关键词「%s」完成：新增 %s 更新 %s 片段 %s ===',
                        cat, kw, r['created'], r['updated'], r['fragments'])
            if got == 0:
                # 该关键词没有有效入库结果，说明大概率无更多数据，直接换分类
                logger.warning('[%s] 关键词「%s」无有效入库结果，跳过后续关键词', cat, kw)
                break
        summary.append((cat, cat_docs, cat_created))
        logger.info('--- [%s] 本分类累计入库 %d 条（新增 %d）---', cat, cat_docs, cat_created)

    logger.info('=' * 60)
    logger.info('全部完成，汇总：新增 %d 条，更新 %d 条，文本片段 %d 条',
                grand['created'], grand['updated'], grand['fragments'])
    for cat, docs, created in summary:
        logger.info('  %s：入库 %d 条（新增 %d）', cat, docs, created)


if __name__ == '__main__':
    main()
