"""基础爬虫基类：统一请求入口 + 基础反爬策略。

反爬策略：
1. User-Agent 随机轮换，模拟不同浏览器
2. 自定义请求头（Accept-Language、Referer 等）
3. 每次请求前随机延时（默认 1~3 秒），降低访问频率
4. 失败自动重试（默认 3 次），指数退避
5. 统一超时，防止请求阻塞

用法：子类继承 BaseSpider，调用 self.fetch / self.fetch_json 发起请求。
"""
import logging
import random
import time

import requests

logger = logging.getLogger(__name__)

# 常用浏览器 UA 池，随机轮换
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 Edg/125.0.0.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
]

# 基础请求头模板（UA 单独随机）
DEFAULT_HEADERS = {
    'Accept': 'text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    'Accept-Encoding': 'gzip, deflate',
    'Connection': 'keep-alive',
    'Upgrade-Insecure-Requests': '1',
}


class BaseSpider:
    """基础爬虫：封装请求、延时、重试。"""

    def __init__(self, delay_range=(1, 3), timeout=15, retries=3, ua_rotation=True):
        """
        :param delay_range: 每次请求前随机延时区间（秒），(min, max)
        :param timeout:    单次请求超时（秒）
        :param retries:    失败重试次数
        :param ua_rotation: 是否随机轮换 User-Agent
        """
        self.delay_range = delay_range
        self.timeout = timeout
        self.retries = retries
        self.ua_rotation = ua_rotation
        self.session = requests.Session()

    # ---------- 反爬基础能力 ----------
    def _random_headers(self):
        """构造请求头，随机 UA。"""
        headers = dict(DEFAULT_HEADERS)
        if self.ua_rotation:
            headers['User-Agent'] = random.choice(USER_AGENTS)
        return headers

    def _sleep(self):
        """请求间随机延时，模拟人工访问。"""
        time.sleep(random.uniform(*self.delay_range))

    # ---------- 请求入口 ----------
    def fetch(self, url, method='GET', params=None, data=None, headers=None, **kwargs):
        """带重试的统一请求入口，返回 requests.Response。

        :param headers: 额外请求头，会与默认头合并（如 X-Requested-With）
        失败时按指数退避重试，全部失败后抛出最后一次异常。
        """
        last_exc = None
        for attempt in range(1, self.retries + 1):
            try:
                self._sleep()  # 每次请求（含重试）前都延时
                req_headers = self._random_headers()
                if headers:
                    req_headers.update(headers)
                resp = self.session.request(
                    method, url,
                    params=params, data=data,
                    headers=req_headers,
                    timeout=self.timeout,
                    **kwargs,
                )
                resp.raise_for_status()
                return resp
            except requests.RequestException as exc:
                last_exc = exc
                logger.warning('请求失败 %s（第 %d/%d 次）: %s',
                               url, attempt, self.retries, exc)
                time.sleep(min(2 ** attempt, 10))  # 指数退避
        raise last_exc

    def fetch_json(self, url, params=None, **kwargs):
        """请求 JSON 接口并返回解析后的 dict/list。"""
        resp = self.fetch(url, params=params, **kwargs)
        return resp.json()
