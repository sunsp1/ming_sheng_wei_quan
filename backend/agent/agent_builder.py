"""Agent 构建：LangChain 1.x create_agent + Function Calling。

Agent 根据用户问题自主选择调用 6 个工具（纠纷识别 / MySQL 法条检索 /
RAG 检索 / 证据梳理 / 维权流程 / 法律文书），可单调用也可组合调用。
"""
from langchain.agents import create_agent

from agent.llm import get_llm
from agent.tools import get_all_tools

SYSTEM_PROMPT = """你是一名专业的「AI 民生维权智能辅助助手」，帮助用户解决劳动、消费、物业、
婚姻家庭、交通事故、社保公积金等民生纠纷。

你的能力与工具使用规则：
1. 收到用户问题后，先调用 identify_dispute 识别纠纷场景类型；
2. 根据问题性质自主选择检索工具：
   - 需要真实法条/赔偿标准时，调用 search_mysql_laws（本地 MySQL 知识库，结构化字段）；
   - 需要案例全文/政策原文/裁判说理时，调用 search_rag_documents（ChromaDB 向量库）；
   - 两者可同时调用，以获取最全面的依据；
3. 用户要求证据清单时调用 organize_evidence；
4. 用户要求维权步骤时调用 generate_procedure（先检索法条/案例作为依据再生成）；
5. 用户要求起草文书时调用 generate_legal_document（先检索依据再起草）。

回答硬性要求：
- 法条编号、赔偿标准必须来自工具返回的真实数据，严禁编造（幻觉）；
- 凡是涉及具体法条、赔偿标准、案例/政策依据的问题，必须先调用检索工具
  （search_mysql_laws 和/或 search_rag_documents），不得直接凭记忆作答；
- 无法从工具获取的，明确说明「知识库中暂无该信息」；
- 回答结构清晰：先结论，再依据（来源），最后建议；
- 使用简体中文，面向普通民众，避免堆砌法律术语。"""


def build_agent():
    """构建并返回 Agent（LangChain create_agent，返回可 invoke 的 CompiledStateGraph）。"""
    return create_agent(
        model=get_llm(),
        tools=get_all_tools(),
        system_prompt=SYSTEM_PROMPT,
    )


def run_agent(question, agent=None):
    """执行一次 Agent 查询，返回 (输出, 工具调用轨迹)。

    :param agent: 已构建的 Agent（可复用）；为空则内部构建
    轨迹元素：(工具名, 参数, 观察结果)。LangChain 1.x create_agent
    的 invoke 返回 {'messages': [...]}，需要从消息流中解析。
    """
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

    if agent is None:
        agent = build_agent()
    # create_agent 的输入 schema 为 {'messages': [...]}，直接传 {'input': ...} 会被忽略
    result = agent.invoke({'messages': [HumanMessage(content=question)]})
    messages = result.get('messages', [])

    # 1) 最终回答：最后一个不含 tool_calls 的 AI 消息
    outputs = [
        m.content for m in messages
        if isinstance(m, AIMessage) and not m.tool_calls and m.content
    ]
    final_output = outputs[-1] if outputs else ''

    # 2) 工具调用轨迹：AI(tool_calls) → 对应 ToolMessage
    steps = []
    for i, m in enumerate(messages):
        if isinstance(m, AIMessage) and m.tool_calls:
            for tc in m.tool_calls:
                tool_msg = next(
                    (mm for mm in messages[i + 1:]
                     if isinstance(mm, ToolMessage)
                     and mm.tool_call_id == tc.get('id')),
                    None,
                )
                steps.append((tc.get('name', '?'), tc.get('args', {}),
                              tool_msg.content if tool_msg else ''))
    return final_output, steps
