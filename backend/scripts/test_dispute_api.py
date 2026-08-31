"""维权接口冒烟测试：注册→登录→提交纠纷(202异步)→轮询详情。

用法（在 backend/ 目录下）：
    python scripts/test_dispute_api.py --username alice --password test123456
    python scripts/test_dispute_api.py           # 默认 ragtest686 / test123456
"""
import argparse
import json
import time
from pathlib import Path

import requests

BASE = 'http://127.0.0.1:8000/api'

DEFAULT_QUESTION = {
    'title': '公司无故辞退不给经济补偿',
    'description': '我在公司工作了三年，最近公司以经营困难为由把我辞退了，'
                   '没有提前通知也没有给经济补偿金，请问我该怎么维权？',
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--username', default='ragtest686')
    parser.add_argument('--password', default='test123456')
    parser.add_argument('--question', default=None, help='自定义纠纷标题|描述')
    parser.add_argument('--file', nargs='*', default=[], help='要上传的凭证文件路径')
    parser.add_argument('--wait', type=int, default=60, help='轮询最长等待秒数')
    args = parser.parse_args()

    question = DEFAULT_QUESTION
    if args.question:
        parts = args.question.split('|')
        question = {'title': parts[0], 'description': parts[1] if len(parts) > 1 else parts[0]}

    # 1. 登录
    r = requests.post(f'{BASE}/auth/login/',
                      json={'username': args.username, 'password': args.password})
    r.raise_for_status()
    token = r.json()['tokens']['access']
    headers = {'Authorization': f'Bearer {token}'}
    print('[1] 登录成功')

    # 2. 提交纠纷（应 202 立即返回，不阻塞；含文件时用 multipart）
    start = time.time()
    files = [('files', (Path(f).name, open(f, 'rb'), 'application/octet-stream'))
             for f in args.file] if args.file else None
    data = {'title': question['title'], 'description': question['description']} if files else question
    r = requests.post(f'{BASE}/dispute/submit/', data=data, files=files or None,
                      headers=headers)
    if files:
        for _, (_, fh, _) in files:
            fh.close()
    assert r.status_code == 202, r.text
    rid = r.json()['id']
    print(f'[2] 提交成功 status=202 耗时={time.time() - start:.2f}s '
          f'记录id={rid} ai_status={r.json()["ai_status"]}')
    if args.file:
        print(f'    上传文件数: {len(args.file)}')

    # 3. 历史记录
    r = requests.get(f'{BASE}/dispute/history/', headers=headers)
    print(f'[3] 历史记录数={len(r.json())}')

    # 4. 轮询详情直至 AI 完成
    interval = 5
    waited = 0
    while waited < args.wait:
        time.sleep(interval)
        waited += interval
        d = requests.get(f'{BASE}/dispute/detail/{rid}/', headers=headers).json()
        if d['ai_status'] in ('success', 'failed'):
            break
    print(f'[4] 轮询完成 ai_status={d["ai_status"]} 等待={waited}s')
    if d['ai_status'] == 'failed':
        print('    ai_error:', d['ai_error'])
        return
    print(f'    工具调用次数: {len(d["ai_steps"])}')
    for name, args_, _ in d['ai_steps']:
        print(f'      - {name} {json.dumps(args_, ensure_ascii=False)[:80]}')
    print('    回答摘要:', d['ai_result'][:200].replace('\n', ' '))


if __name__ == '__main__':
    main()
