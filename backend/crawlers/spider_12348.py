"""中国法律服务网（12348）法律案例库爬虫。

站点特性：
- ASP.NET MVC，列表页 /LawMultiSearch 服务端渲染
- JSL 反爬：必须用完整浏览器请求头先访问列表页拿到会话 cookie，
  否则直接请求会返回 403
- 搜索结果通过 POST /LawMultiSearch/Search 返回 HTML 表格片段
- 详情页 /Detail?dbID=..&dbName=..&sysID=.. 服务端渲染，正文按
  【案情简介】【案件点评】等 h6 段落组织（不同案例库段落名不同）

本爬虫只产出原始文本数据入库，不做向量化。
"""
import logging
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from apps.core.models import LawKnowledge
from crawlers.base_spider import BaseSpider
from crawlers.legal_spider import save_parsed_record

logger = logging.getLogger(__name__)

BASE_URL = 'https://alk.12348.gov.cn'
LIST_URL = f'{BASE_URL}/LawMultiSearch'
SEARCH_URL = f'{BASE_URL}/LawMultiSearch/Search'

# 法条引用正则：如 《中华人民共和国劳动合同法》第四十六条
LAW_ARTICLE_RE = re.compile(r'《[^》]{2,40}》第[^条号]{1,15}条')

# 分类推断关键词（按标题 + 正文前若干字命中打分）
CATEGORY_KEYWORDS = {
    LawKnowledge.Category.LABOR: ['劳动', '工资', '工伤', '劳动合同', '加班', '劳务'],
    LawKnowledge.Category.CONSUME: ['消费', '退货', '网购', '商品', '欺诈', '三倍赔偿'],
    LawKnowledge.Category.PROPERTY: ['物业', '业主', '小区', '物业费'],
    LawKnowledge.Category.MARRIAGE: ['婚姻', '离婚', '抚养', '赡养', '继承', '彩礼'],
    LawKnowledge.Category.TRAFFIC: ['交通事故', '交强险', '机动车', '理赔', '肇事'],
    LawKnowledge.Category.SOCIAL_SECURITY: ['社保', '公积金', '养老金', '失业', '工伤保险'],
}

# 段落标题 → 片段类型
SECTION_TYPE_RULES = [
    (('案情', '事实', '经过', '简介'), 'case_full_text'),
    (('法律', '法条', '依据', '规定', '相关法'), 'policy_original'),
    (('评析', '点评', '分析', '审理', '处理', '结果', '调解', '裁决'), 'judgment_reasoning'),
]


class Law12348Spider(BaseSpider):
    """中国法律服务网法律案例库爬虫。"""

    def __init__(self, delay_range=(2, 4), timeout=20, retries=3, **kwargs):
        # 政务站点：延时放宽，避免触发更严格的反爬
        super().__init__(delay_range=delay_range, timeout=timeout,
                         retries=retries, **kwargs)
        self._init_session()

    # ---------- 会话预热（通过 JSL 防护） ----------
    def _init_session(self):
        # 必须走 self.fetch：UA/浏览器头由 fetch 统一注入，
        # 直接 session.get 会因缺 UA 被 JSL 拦截返回 403
        self.session.headers['Accept-Language'] = 'zh-CN,zh;q=0.9,en;q=0.8'
        self.session.headers['Referer'] = LIST_URL
        self.fetch(LIST_URL)

    # ---------- 搜索 ----------
    def search(self, keywords, page=1, page_size=10):
        """POST 搜索接口，返回 ([(title, detail_url)], total)。"""
        data = {
            'searchField': '案例全文',
            'keywords': keywords,
            'checkDatabaseID': '',
            'pageIndexNow': str(page),
            'pageSizeNow': str(page_size),
            'sortField': '',
            'sortDescAsc': '',
            'listOrabst': '',
            'classCode': '',
            'fieldName': '关键词',
            'fieldValue': '',
            'currentSubid': '0',
            'caseTimeValue': '',
            'businessTypeName': '',
            'areaName': '',
            'Type': '0',
            'ParentDbId': '',
        }
        resp = self.fetch(
            SEARCH_URL, method='POST', data=data,
            headers={'X-Requested-With': 'XMLHttpRequest'},
        )
        soup = BeautifulSoup(resp.text, 'html.parser')

        items = []
        for a in soup.find_all('a', href=re.compile(r'/Detail\?dbID=')):
            url = urljoin(BASE_URL, a['href'].replace('&amp;', '&'))
            title = (a.get('title') or a.get_text(strip=True) or '').strip()
            if title:
                items.append((title, url))

        # 分页区文本（可能含「共 N 条」），解析失败不影响流程
        total = 0
        pager = soup.find(class_=re.compile(r'pagenav|page'))
        pager_text = pager.get_text('', strip=True) if pager else resp.text
        m = re.search(r'共\s*(\d+)\s*条', pager_text)
        if m:
            total = int(m.group(1))
        return items, total

    # ---------- 详情页 ----------
    def fetch_detail(self, detail_url):
        resp = self.fetch(detail_url)
        return BeautifulSoup(resp.text, 'html.parser')

    @staticmethod
    def _split_sections(text):
        """按【段落标题】切分正文，返回 [(title, body), ...]。"""
        sections = []
        cur_title, cur_body = None, []
        for line in (l.strip() for l in text.splitlines() if l.strip()):
            m = re.match(r'^【(.{1,20})】$', line)
            if m:
                if cur_title:
                    sections.append((cur_title, '\n'.join(cur_body)))
                cur_title, cur_body = m.group(1), []
            else:
                cur_body.append(line)
        if cur_title:
            sections.append((cur_title, '\n'.join(cur_body)))
        return sections

    @staticmethod
    def _infer_category(text):
        """根据文本关键词推断纠纷分类，默认 other。"""
        best, best_score = LawKnowledge.Category.OTHER, 0
        for category, words in CATEGORY_KEYWORDS.items():
            score = sum(text.count(w) for w in words)
            if score > best_score:
                best, best_score = category, score
        return best

    @staticmethod
    def _extract_compensation_standard(text):
        """尽力提取赔偿标准：如 '支付经济补偿...个月工资' / '赔偿...元'。"""
        patterns = [
            r'(经济补偿[^。；]{2,60}个月工资)',
            r'(赔偿[^。；]{2,60}元)',
            r'(支付[^。；]{2,60}元)',
            r'(三倍赔偿[^。；]{0,30})',
        ]
        for pat in patterns:
            m = re.search(pat, text)
            if m:
                return m.group(1)
        return ''

    def parse_detail(self, soup, list_title):
        """解析详情页 → (knowledge_dict, fragments)。"""
        h3 = soup.find('h3')
        title = h3.get_text(strip=True) if h3 else list_title

        # 定位正文容器：文本含 '案例内容' 的 h5 的父节点
        content_el = None
        for h5 in soup.find_all('h5'):
            if '案例内容' in h5.get_text(strip=True):
                content_el = h5.parent
                break
        body_text = (
            content_el.get_text('\n', strip=True)
            if content_el else soup.get_text('\n', strip=True)
        )

        sections = self._split_sections(body_text)
        if not sections:
            sections = [('', body_text)]

        # 结构化字段
        law_articles = sorted(set(LAW_ARTICLE_RE.findall(body_text)))
        category = self._infer_category(title + body_text[:300])

        knowledge = {
            'title': title,
            'category': category,
            'summary': body_text[:200],
            'content': body_text,
            'keywords': '',
            'source': f'中国法律服务网',
            'law_article_no': '；'.join(law_articles)[:100],
            'compensation_standard': self._extract_compensation_standard(body_text),
        }

        # 长文本片段：段落标题按规则映射到片段类型
        fragments = []
        for sec_title, sec_body in sections:
            frag_type = None
            for keywords, target in SECTION_TYPE_RULES:
                if any(k in sec_title for k in keywords):
                    frag_type = target
                    break
            if frag_type == 'case_full_text' and len(sec_body) > 30:
                fragments.append(
                    {'fragment_type': 'case_full_text', 'content': sec_body})
        # 法条片段：正文引用 + 分段中的法条段落
        law_text = '\n'.join(
            body for t, body in sections
            if any(k in t for k in ('法律', '法条', '依据', '规定'))
        )
        if law_text:
            fragments.append(
                {'fragment_type': 'policy_original', 'content': law_text})
        # 评析/结果段落
        reasoning = '\n'.join(
            body for t, body in sections
            if any(k in t for k in ('评析', '点评', '审理', '处理', '结果', '调解', '裁决'))
        )
        if reasoning:
            fragments.append(
                {'fragment_type': 'judgment_reasoning', 'content': reasoning})

        return knowledge, fragments

    # ---------- 主流程 ----------
    def run(self, keywords='劳动纠纷', limit=5, page_size=10):
        """搜索并抓取前 limit 条详情落库。返回统计 dict。"""
        items, total = self.search(keywords, page=1, page_size=page_size)
        logger.info('12348 搜索「%s」命中 %d 条', keywords, total)

        created_count = updated_count = 0
        fragment_count = 0
        for title, url in items[:limit] if limit else items:
            try:
                soup = self.fetch_detail(url)
                knowledge, fragments = self.parse_detail(soup, title)
                if not fragments:
                    logger.warning('详情无有效段落，跳过: %s', title)
                    continue
                obj, created = save_parsed_record(knowledge, fragments)
                fragment_count += len(fragments)
                if created:
                    created_count += 1
                    logger.info('新增: %s', obj.title)
                else:
                    updated_count += 1
                    logger.info('更新: %s', obj.title)
            except Exception as exc:  # noqa: BLE001 单条失败不中断整体
                logger.error('抓取/入库失败，跳过「%s」: %s', title, exc)

        return {'created': created_count, 'updated': updated_count,
                'fragments': fragment_count, 'total_matched': total}
