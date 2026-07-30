"""LLM 统一封装 — DeepSeek V4 Pro API（OpenAI 兼容）

所有 LLM 调用必须通过本模块，禁止其他代码直接调用 LLM API。
支持：普通调用、流式调用、结构化输出、超时重试。
"""

from __future__ import annotations

import asyncio
import logging
from typing import AsyncGenerator, Type, TypeVar

from langchain_openai import ChatOpenAI
from langchain_core.messages import BaseMessage, AIMessageChunk
from pydantic import BaseModel

from app.config import settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# ─── 单例 LLM 实例 ─────────────────────────────────────

_llm_instance: ChatOpenAI | None = None


def get_llm(temperature: float | None = None, streaming: bool = False) -> ChatOpenAI:
    """获取 LLM 客户端实例（OpenAI 兼容协议对接 DeepSeek）"""
    global _llm_instance
    if _llm_instance is None or streaming:
        _llm_instance = ChatOpenAI(
            model=settings.deepseek_model,
            openai_api_key=settings.deepseek_api_key,
            openai_api_base=settings.deepseek_base_url,
            temperature=temperature if temperature is not None else settings.llm_temperature,
            timeout=settings.llm_timeout,
            max_retries=settings.llm_max_retries,
            streaming=streaming,
        )
    return _llm_instance


async def chat(
    messages: list[BaseMessage],
    temperature: float | None = None,
) -> str:
    """普通调用，返回完整文本。带超时重试。"""
    llm = get_llm(temperature=temperature)
    for attempt in range(settings.llm_max_retries):
        try:
            response = await llm.ainvoke(messages)
            return response.content
        except Exception as e:
            logger.warning(f"LLM call attempt {attempt + 1} failed: {e}")
            if attempt == settings.llm_max_retries - 1:
                raise
            await asyncio.sleep(2 ** attempt)
    return ""


async def chat_stream(
    messages: list[BaseMessage],
    temperature: float | None = None,
) -> AsyncGenerator[str, None]:
    """流式调用，逐 token yield。"""
    llm = get_llm(temperature=temperature, streaming=True)
    try:
        async for chunk in llm.astream(messages):
            if isinstance(chunk, AIMessageChunk) and chunk.content:
                yield chunk.content
    except Exception as e:
        logger.error(f"LLM stream error: {e}")
        raise


async def chat_structured(
    messages: list[BaseMessage],
    schema: Type[T],
    temperature: float | None = None,
) -> T:
    """结构化输出调用，返回 Pydantic 模型实例。带重试。"""
    llm = get_llm(temperature=temperature if temperature is not None else 0.3)
    structured_llm = llm.with_structured_output(schema, method="function_calling")
    for attempt in range(settings.llm_max_retries):
        try:
            result = await structured_llm.ainvoke(messages)
            return result
        except Exception as e:
            logger.warning(f"Structured LLM call attempt {attempt + 1} failed: {e}")
            if attempt == settings.llm_max_retries - 1:
                raise
            await asyncio.sleep(2 ** attempt)
    raise RuntimeError("Unreachable")
