"""present_question 节点 — 取出当前题，构造面试官提问消息"""

import uuid
import logging
from datetime import datetime, timezone
from app.graph.state import InterviewState

logger = logging.getLogger(__name__)


async def present_question(state: InterviewState) -> dict:
    """取出 current_index 对应的题目，生成面试官消息。"""
    current_index = state["current_index"]
    questions = state["questions"]
    question = questions[current_index]

    logger.info(f"[{state['session_id']}] present_question: Q{current_index + 1} - {question['id']}")

    msg_id = f"msg_q{current_index}_{uuid.uuid4().hex[:6]}"
    now = datetime.now(timezone.utc).isoformat()

    interviewer_msg = {
        "msg_id": msg_id,
        "role": "interviewer",
        "message_type": "question",
        "question_index": current_index,
        "followup_round": 0,
        "content": question["question"],
        "created_at": now,
    }

    return {
        "current_question": question,
        "followup_count": 0,
        "conversation": [interviewer_msg],
        "user_answer": "",
        "evaluation": {},
        "messages": [interviewer_msg],
    }
