"""LLM 工厂：基于 OpenAI 兼容协议（DeepSeek），支持 Function Calling。

模块级缓存单例，避免重复创建连接。
"""
from langchain_openai import ChatOpenAI

from agent.config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_TEMPERATURE

_llm = None


def get_llm(temperature=None):
    """获取全局 LLM 实例（单例）。"""
    global _llm
    if _llm is None:
        _llm = ChatOpenAI(
            model=LLM_MODEL,
            base_url=LLM_BASE_URL,
            api_key=LLM_API_KEY,
            temperature=LLM_TEMPERATURE if temperature is None else temperature,
        )
    return _llm
