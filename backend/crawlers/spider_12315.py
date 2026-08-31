"""全国12315消费投诉信息公示平台爬虫。

站点特性：
- Vue SPA，数据接口统一前缀 https://tsgs.12315.cn/zjtsgs_server/
- 核心接口 GET /tEntryEs/listMainPub 返回 JSON，无需登录
- 网关限流严格：连续请求会返回 502，必须放宽延时、控制抓取量

本爬虫只产出原始文本数据入库，不做向量化。
"""
import logging

from apps.core.models import LawKnowledge
from crawlers.base_spider import BaseSpider
from crawlers.legal_spider import save_parsed_record

logger = logging.getLogger(__name__)

API_BASE = 'https://tsgs.12315.cn/zjtsgs_server'

# 消费维权关联法条（公示数据本身不含法条，用消保法原文作为政策原文片段）
CONSUME_LAW_TEXT = (
    '《中华人民共和国消费者权益保护法》第五十五条：经营者提供商品或者服务有欺诈行为的，'
    '应当按照消费者的要求增加赔偿其受到的损失，增加赔偿的金额为消费者购买商品的价款'
    '或者接受服务的费用的三倍；增加赔偿的金额不足五百元的，为五百元。'
)


class Tsgs12315Spider(BaseSpider):
    """全国12315消费投诉信息公示平台爬虫。"""

    def __init__(self, delay_range=(3, 6), timeout=20, retries=4, **kwargs):
        # 该站网关限流严格（连续请求 502），延时放宽、重试增多
        super().__init__(delay_range=delay_range, timeout=timeout,
                         retries=retries, **kwargs)
        self.session.headers['Referer'] = 'https://tsgs.12315.cn/'

    # ---------- 数据获取 ----------
    def fetch_records(self, keyword, page=1, page_size=10):
        """分页拉取投诉公示列表，返回 (rows, total)。"""
        data = self.fetch_json(
            f'{API_BASE}/tEntryEs/listMainPub',
            params={
                'citycode': '',
                'keyword': keyword,
                'pageNumber': page,
                'pageSize': page_size,
                'searchtype': '1',
            },
        )
        payload = data.get('data', {}) or {}
        return payload.get('rows', []) or [], payload.get('total', 0)

    # ---------- 解析 ----------
    def parse_record(self, row):
        """单条投诉记录 → (knowledge_dict, fragments)。"""
        ent_name = row.get('entName', '') or '未知企业'
        regi_no = row.get('regiNo', '') or ''
        int_date = row.get('intDate', '') or ''
        content = (row.get('contentOld') or row.get('content')
                   or '暂无投诉内容公示')
        hand_result = (row.get('handResultName') or row.get('handResult')
                       or '暂无处理结果公示')
        problem = row.get('contentCutProblem', '') or ''

        title = f'{ent_name} 消费投诉公示（{int_date}）'
        if regi_no:
            title += f' [{regi_no}]'
        keywords = '消费投诉,' + problem.replace('，', ',')

        knowledge = {
            'title': title,
            'category': LawKnowledge.Category.CONSUME,
            'summary': content[:200],
            'content': content,
            'keywords': keywords.strip(','),
            'source': '全国12315消费投诉信息公示平台',
            'law_article_no': '《中华人民共和国消费者权益保护法》第五十五条',
            'compensation_standard': '',
        }
        fragments = [
            {'fragment_type': 'case_full_text', 'content': content},
            {'fragment_type': 'policy_original', 'content': CONSUME_LAW_TEXT},
            {'fragment_type': 'judgment_reasoning',
             'content': f'投诉问题类别：{problem}\n处理结果：{hand_result}'},
        ]
        return knowledge, fragments

    # ---------- 主流程 ----------
    def run(self, keywords='手机', limit=5, page_size=10):
        """搜索并抓取前 limit 条落库。返回统计 dict。"""
        rows, total = self.fetch_records(keywords, page=1, page_size=page_size)
        logger.info('12315 搜索「%s」命中 %d 条', keywords, total)

        created_count = updated_count = 0
        fragment_count = 0
        for row in rows[:limit] if limit else rows:
            try:
                knowledge, fragments = self.parse_record(row)
                obj, created = save_parsed_record(knowledge, fragments)
                fragment_count += len(fragments)
                if created:
                    created_count += 1
                    logger.info('新增: %s', obj.title)
                else:
                    updated_count += 1
                    logger.info('更新: %s', obj.title)
            except Exception as exc:  # noqa: BLE001 单条失败不中断整体
                logger.error('解析/入库失败，跳过: %s', exc)

        return {'created': created_count, 'updated': updated_count,
                'fragments': fragment_count, 'total_matched': total}
