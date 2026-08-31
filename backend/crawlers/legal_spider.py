"""法律维权数据爬虫：采集并落库。

职责划分：
1. 结构化字段（纠纷类型/法条编号/赔偿标准等）→ LawKnowledge 表
2. 长文本（案例全文/政策原文/裁判说理）→ LawTextFragment 表，逐条按序切分
3. 只产出原始文本数据，不做向量化入库（向量化由后续 RAG 流水线处理）

数据来源：
- demo：读取内置样本（crawlers/sample_data/legal_samples.json），离线可跑
- URL：指向返回 JSON 列表（或 {"records": [...]}）的接口
"""
import json
import logging
from pathlib import Path

from apps.core.models import LawKnowledge, LawTextFragment
from crawlers.base_spider import BaseSpider

logger = logging.getLogger(__name__)

SAMPLE_DATA_PATH = Path(__file__).parent / 'sample_data' / 'legal_samples.json'


def save_parsed_record(knowledge, fragments):
    """共享落库函数：knowledge → LawKnowledge，fragments → LawTextFragment。

    供 demo / 12348 / 12315 等所有来源统一使用。
    按标题去重：已存在则更新，不存在则新建。
    返回 (obj, created)。
    """
    obj, created = LawKnowledge.objects.update_or_create(
        title=knowledge['title'],
        defaults=knowledge,
    )
    # 长文本片段：简单起见先删后建（数据量小；后续可改为增量/比对更新）
    obj.fragments.all().delete()
    for index, frag in enumerate(fragments, start=1):
        LawTextFragment.objects.create(
            law_knowledge=obj,
            fragment_type=frag['fragment_type'],
            fragment_index=index,
            content=frag['content'],
        )
    return obj, created


class LawDataSpider(BaseSpider):
    """法律维权数据爬虫。"""

    # ---------- 数据获取 ----------
    def fetch_records(self, source):
        """获取原始记录列表（list[dict]）。"""
        if source == 'demo':
            with open(SAMPLE_DATA_PATH, encoding='utf-8') as f:
                return json.load(f)['records']
        # 网络来源：source 为 JSON 接口地址
        data = self.fetch_json(source)
        # 兼容 {"records": [...]} 或直接是 list 两种返回结构
        return data.get('records', data) if isinstance(data, dict) else data

    # ---------- 解析 ----------
    def parse_record(self, record):
        """解析单条记录 → (knowledge_dict, fragments)。

        knowledge_dict: LawKnowledge 的结构化字段（category 即纠纷类型）
        fragments: list[{'fragment_type', 'content'}] 长文本片段
        """
        knowledge = {
            'title': record['title'],
            'category': record.get('category', LawKnowledge.Category.OTHER),
            'summary': record.get('summary', ''),
            'content': record.get('content', ''),
            'keywords': record.get('keywords', ''),
            'source': record.get('source', ''),
            # 结构化字段：法条编号 / 赔偿标准
            'law_article_no': record.get('law_article_no', ''),
            'compensation_standard': record.get('compensation_standard', ''),
        }
        fragments = [
            {'fragment_type': frag['fragment_type'], 'content': frag['content']}
            for frag in record.get('fragments', [])
        ]
        return knowledge, fragments

    # ---------- 落库 ----------
    def save_record(self, record):
        """单条记录写入 MySQL：LawKnowledge + LawTextFragment。"""
        knowledge, fragments = self.parse_record(record)
        return save_parsed_record(knowledge, fragments)

    # ---------- 主流程 ----------
    def run(self, source='demo', limit=None):
        """运行爬虫。返回统计 dict。"""
        records = self.fetch_records(source)
        if limit:
            records = records[:limit]

        created_count = updated_count = 0
        fragment_count = 0
        for record in records:
            try:
                obj, created = self.save_record(record)
                fragment_count += obj.fragments.count()
                if created:
                    created_count += 1
                    logger.info('新增知识文档: %s', obj.title)
                else:
                    updated_count += 1
                    logger.info('更新知识文档: %s', obj.title)
            except (KeyError, ValueError, TypeError) as exc:
                logger.error('记录解析/入库失败，跳过: %s', exc)

        logger.info(
            '爬虫完成: 新增 %d，更新 %d，片段共 %d',
            created_count, updated_count, fragment_count,
        )
        return {
            'created': created_count,
            'updated': updated_count,
            'fragments': fragment_count,
        }
