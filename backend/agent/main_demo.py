"""AI Agent 本地测试脚本：直接运行即可完整测试 Agent 逻辑（不启动 Web 服务）。

用法：
    python agent/main_demo.py                    # 跑预设测试问题
    python agent/main_demo.py -i                 # 交互式问答
    python agent/main_demo.py -q "你的问题"       # 单条问题
    python agent/main_demo.py --no-steps         # 不打印工具调用轨迹

说明：
- 首次运行需联网调用大模型（.env 中 LLM_API_KEY）
- 工具可访问本地 MySQL（law_knowledge）与 ChromaDB（向量库）
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django  # noqa: E402

django.setup()

from agent.agent_builder import build_agent  # noqa: E402
from agent.tools import TOOL_DESCRIPTIONS  # noqa: E402

# 预设测试问题（覆盖不同场景，验证 Agent 工具选择能力）
TEST_QUESTIONS = [
    '公司把我辞退了，经济补偿应该给几个月工资？',
    '网上买到了假手机，商家不承认，我能要求三倍赔偿吗？想先看下相关法条',
    '我工伤了公司不给赔偿，想申请法律援助，需要准备哪些证据？',
    '物业起诉我不交物业费，我该怎么办？顺便帮我起草一份答辩思路',
]


def print_steps(steps):
    """打印 Agent 的工具调用轨迹。"""
    if not steps:
        print('  （本轮未调用任何工具）')
        return
    print(f'  [工具调用轨迹] 共 {len(steps)} 次调用')
    for i, (name, args, observation) in enumerate(steps, 1):
        desc = TOOL_DESCRIPTIONS.get(name, name)
        print(f'    {i}. {desc}（{name}） 参数: {args}')
        print(f'       返回: {str(observation)[:180]}{"..." if len(str(observation)) > 180 else ""}')


def run_one(agent, question, show_steps=True):
    """执行一次问答并打印结果。"""
    from agent.agent_builder import run_agent

    print('=' * 70)
    print(f'问题: {question}')
    print('-' * 70)
    output, steps = run_agent(question, agent=agent)
    if show_steps:
        print_steps(steps)
        print('-' * 70)
    print('回答:')
    print(output)
    print()


def main():
    parser = argparse.ArgumentParser(description='AI Agent 本地测试')
    parser.add_argument('-i', '--interactive', action='store_true',
                        help='交互式问答模式')
    parser.add_argument('-q', '--question', default=None, help='单条问题')
    parser.add_argument('--no-steps', action='store_true',
                        help='不打印工具调用轨迹')
    args = parser.parse_args()

    show_steps = not args.no_steps
    print('构建 Agent 中（首次加载大模型配置）...')
    agent = build_agent()

    if args.interactive:
        print('进入交互模式，输入 exit 退出\n')
        while True:
            q = input('你: ').strip()
            if q.lower() in ('exit', 'quit', 'q'):
                break
            if q:
                run_one(agent, q, show_steps)
        return

    if args.question:
        run_one(agent, args.question, show_steps)
        return

    for q in TEST_QUESTIONS:
        run_one(agent, q, show_steps)


if __name__ == '__main__':
    main()
