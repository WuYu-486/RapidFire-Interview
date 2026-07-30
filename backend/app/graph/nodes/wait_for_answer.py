"""wait_for_answer 节点 — 挂起等待用户提交回答

Python 3.10 兼容方案：使用 NodeInterrupt 代替 interrupt() 原语。
机制：首次执行时 raise NodeInterrupt 挂起图；
API 层通过 aupdate_state 注入 user_answer 后 ainvoke(None) 恢复，
节点重新执行时检测到 user_answer 非空则正常返回。
"""

import uuid
import logging
from datetime import datetime, timezone
from langgraph.errors import NodeInterrupt
from app.graph.state import InterviewState

logger = logging.getLogger(__name__)


async def wait_for_answer(state: InterviewState) -> dict:
    """等待用户回答。首次执行挂起，恢复后构造消息返回。"""
    user_answer = state.get("user_answer", "")

    # 如果没有回答，挂起等待
    if not user_answer:
        raise NodeInterrupt(f"awaiting_answer:Q{state.get('current_index', 0)}")

    # 有回答了（通过 aupdate_state 注入），构造消息
    current_index = state.get("current_index", 0)
    followup_count = state.get("followup_count", 0)

    logger.info(f"[{state.get('session_id', '')}] wait_for_answer resumed: Q{current_index + 1}, round={followup_count}")

    msg_id = f"msg_a{current_index}_{uuid.uuid4().hex[:6]}"
    now = datetime.now(timezone.utc).isoformat()

    user_msg = {
        "msg_id": msg_id,
        "role": "user",
        "message_type": "answer",
        "question_index": current_index,
        "followup_round": followup_count,
        "content": user_answer,
        "created_at": now,
    }

    conversation = list(state.get("conversation", []))
    conversation.append(user_msg)

    return {
        "conversation": conversation,
        "messages": [user_msg],
    }
