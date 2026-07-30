"""ask_followup 节点 — 根据评估生成追问，followup_count += 1"""

import uuid
import logging
from datetime import datetime, timezone
from langchain_core.messages import HumanMessage, SystemMessage
from app.graph.state import InterviewState
from app.llm.client import chat
from app.prompts.interviewer import FOLLOWUP_PROMPT

logger = logging.getLogger(__name__)

_DECISION_DESC = {
    "shallow": "正确但深度不够",
    "partial_wrong": "部分内容有误",
    "wrong": "回答错误",
}


async def ask_followup(state: InterviewState) -> dict:
    """生成追问消息，followup_count +1。"""
    question = state["current_question"]
    evaluation = state.get("evaluation", {})
    followup_count = state.get("followup_count", 0)
    new_count = followup_count + 1

    prompt = FOLLOWUP_PROMPT.format(
        question=question["question"],
        answer=state["user_answer"],
        evaluation_desc=_DECISION_DESC.get(evaluation.get("decision", ""), "需要补充"),
        followup_hint=evaluation.get("followup_hint", "请深入解释底层原理"),
    )

    messages = [
        SystemMessage(content="你是一位资深技术面试官，正在追问候选人。只输出追问问题。"),
        HumanMessage(content=prompt),
    ]

    followup_text = await chat(messages, temperature=0.7)

    msg_id = f"msg_f{state['current_index']}_{uuid.uuid4().hex[:6]}"
    now = datetime.now(timezone.utc).isoformat()

    followup_msg = {
        "msg_id": msg_id,
        "role": "interviewer",
        "message_type": "followup",
        "question_index": state["current_index"],
        "followup_round": new_count,
        "content": followup_text,
        "created_at": now,
    }

    conversation = list(state.get("conversation", []))
    conversation.append(followup_msg)

    logger.info(f"[{state['session_id']}] ask_followup Q{state['current_index'] + 1}: round={new_count}")

    return {
        "followup_count": new_count,
        "conversation": conversation,
        "messages": [followup_msg],
        "user_answer": "",  # 重置，让 wait_for_answer 再次挂起等待新回答
    }
