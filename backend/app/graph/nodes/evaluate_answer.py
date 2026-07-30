"""evaluate_answer 节点 — LLM 评估回答质量，输出结构化决策"""

import logging
from langchain_core.messages import HumanMessage, SystemMessage
from app.graph.state import InterviewState
from app.llm.client import chat_structured
from app.models.schemas import EvaluationResult
from app.prompts.evaluate import EVALUATE_PROMPT

logger = logging.getLogger(__name__)


async def evaluate_answer(state: InterviewState) -> dict:
    """评估用户回答，输出 EvaluationResult（decision 用于条件边路由）。"""
    question = state["current_question"]
    conversation = state.get("conversation", [])

    # 构造对话上下文文本
    conv_text = "\n".join(
        f"{'面试官' if m['role'] == 'interviewer' else '候选人'}：{m['content']}"
        for m in conversation
    )

    prompt = EVALUATE_PROMPT.format(
        question=question["question"],
        dimension=question.get("dimension", "基础知识"),
        reference_points="、".join(question.get("reference_points", [])),
        answer=state["user_answer"],
        conversation=conv_text,
    )

    messages = [
        SystemMessage(content="你是技术面试评估专家，请严格按 JSON schema 输出评估结果。"),
        HumanMessage(content=prompt),
    ]

    evaluation = await chat_structured(messages, EvaluationResult, temperature=0.2)

    logger.info(
        f"[{state['session_id']}] evaluate_answer Q{state['current_index'] + 1}: "
        f"decision={evaluation.decision}, correctness={evaluation.correctness}"
    )

    return {"evaluation": evaluation.model_dump()}
