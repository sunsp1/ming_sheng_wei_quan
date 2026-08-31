"""手动运行法律维权数据爬虫。

用法：
    # 内置样本（离线）
    python manage.py run_spider --source demo

    # 中国法律服务网（12348）法条/案例库
    python manage.py run_spider --source 12348 --keywords 劳动纠纷 --limit 5

    # 全国12315消费投诉信息公示平台
    python manage.py run_spider --source 12315 --keywords 手机 --limit 5

    # 调试：只取前 1 条
    python manage.py run_spider --source demo --limit 1

说明：
- 本命令只采集并落库原始数据，不做向量化；
- 人民法院案例库（rmfyalk.court.gov.cn）列表/详情均需 OAuth2 登录，
  未登录返回 401，暂不支持匿名抓取，故未提供 source。
"""
from django.core.management.base import BaseCommand

from crawlers.legal_spider import LawDataSpider
from crawlers.spider_12315 import Tsgs12315Spider
from crawlers.spider_12348 import Law12348Spider

SPIDERS = {
    'demo': LawDataSpider,
    '12348': Law12348Spider,
    '12315': Tsgs12315Spider,
}


class Command(BaseCommand):
    help = '运行法律维权数据爬虫，结果写入 law_knowledge / law_text_fragment 表'

    def add_arguments(self, parser):
        parser.add_argument(
            '--source', default='demo', choices=list(SPIDERS),
            help='数据来源：demo=内置样本（默认）/ 12348=中国法律服务网 / 12315=12315消费投诉',
        )
        parser.add_argument(
            '--keywords', default='劳动纠纷',
            help='搜索关键词（12348/12315 来源有效）',
        )
        parser.add_argument(
            '--limit', type=int, default=5,
            help='最多采集前 N 条（默认 5，控制抓取量）',
        )
        parser.add_argument(
            '--page-size', type=int, default=10,
            help='每页条数（默认 10）',
        )

    def handle(self, *args, **options):
        spider_cls = SPIDERS[options['source']]
        spider = spider_cls()
        result = spider.run(
            keywords=options['keywords'],
            limit=options['limit'],
            page_size=options['page_size'],
        )
        self.stdout.write(self.style.SUCCESS(
            f'爬取完成：新增 {result["created"]} 条，更新 {result["updated"]} 条，'
            f'文本片段 {result["fragments"]} 条'
        ))
        self.stdout.write(self.style.WARNING(
            '提示：以上记录 is_vectorized=False，待后续 RAG 流水线向量化后，'
            '执行 python manage.py mark_vectorized --ids <主键> 标记'
        ))
