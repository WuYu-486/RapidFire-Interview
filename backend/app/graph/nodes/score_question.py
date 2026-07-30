"""score_question 节点 — LLM 综合评分（4 维度 + 加权总分）"""

import uuid
import logging
from datetime import datetime, timezone
from langchain_core.messages import HumanMessage, SystemMessage
from app.graph.state import InterviewState
from app.llm.client import chat_structured
from app.models.schemas import DimensionScores
from app.prompts.score import SCORE_PROMPT
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class ScoreOutput(BaseModel):
    """LLM 评分输出 schema"""
    knowledge: int = Field(ge=0, le=10)
    depth: int = Field(ge=0, le=10)
    practice: int = Field(ge=0, le=10)
    expression: int = Field(ge=0, le=10)
    comment: str
    dimension_tag: str


async def score_question(state: InterviewState) -> dict:
    """对当前题目的所有回答综合评分。"""
    question = state["current_question"]
    conversation = state.get("conversation", [])
    followup_count = state.get("followup_count", 0)
    current_index = state["current_index"]

    conv_text = "\n".join(
        f"{'面试官' if m['role'] == 'interviewer' else '候选人'}：{m['content']}"
        for m in conversation
    )

    prompt = SCORE_PROMPT.format(
        question=question["question"],
        dimension=question.get("dimension", "基础知识"),
        reference_points="、".join(question.get("reference_points", [])),
        conversation=conv_text,
    )

    messages = [
        SystemMessage(content="你是技术面试评分专家，请严格按 JSON schema 输出评分。"),
        HumanMessage(content=prompt),
    ]

    score_output = await chat_structured(messages, ScoreOutput, temperature=0.2)

    # 计算加权总分
    total = round(
        score_output.knowledge * 0.25
        + score_output.depth * 0.30
        + score_output.practice * 0.25
        + score_output.expression * 0.20,
        1,
    )

    question_score = {
        "question_index": current_index,
        "question_id": question["id"],
        "text": question["question"],
        "dimensions": {
            "knowledge": score_output.knowledge,
            "depth": score_output.depth,
            "practice": score_output.practice,
            "expression": score_output.expression,
        },
        "total": total,
        "comment": score_output.comment,
        "followup_used": followup_count,
        "dimension_tag": score_output.dimension_tag,
    }

    # 评分消息（展示给用户）
    msg_id = f"msg_s{current_index}_{uuid.uuid4().hex[:6]}"
    now = datetime.now(timezone.utc).isoformat()
    score_msg = {
        "msg_id": msg_id,
        "role": "system",
        "message_type": "score",
        "question_index": current_index,
        "followup_round": None,
        "content": score_output.comment,
        "score": question_score,
        "created_at": now,
    }

    question_scores = list(state.get("question_scores", []))
    question_scores.append(question_score)

    logger.info(f"[{state['session_id']}] score_question Q{current_index + 1}: total={total}")

    return {
        "question_scores": question_scores,
        "messages": [score_msg],
    }
