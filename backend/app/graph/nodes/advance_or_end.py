"""advance_or_end 节点 — 纯逻辑：current_index += 1，路由到下一题或报告"""

import logging
from app.graph.state import InterviewState

logger = logging.getLogger(__name__)


async def advance_or_end(state: InterviewState) -> dict:
    """current_index +1，清空当前题交互状态。"""
    new_index = state["current_index"] + 1

    logger.info(
        f"[{state['session_id']}] advance_or_end: "
        f"Q{state['current_index'] + 1} done → next_index={new_index}"
    )

    return {
        "current_index": new_index,
        "current_question": {},
        "user_answer": "",
        "followup_count": 0,
        "conversation": [],
        "evaluation": {},
    }
