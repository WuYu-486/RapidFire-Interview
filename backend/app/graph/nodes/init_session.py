"""init_session 节点 — 初始化会话，生成 8 题序列"""

import json
import logging
from app.graph.state import InterviewState
from app.services.question_selector import select_questions

logger = logging.getLogger(__name__)


async def init_session(state: InterviewState) -> dict:
    """根据 position + difficulty 生成 8 题序列，写入 State。"""
    position = state["position"]
    difficulty = state["difficulty"]
    session_id = state["session_id"]

    logger.info(f"[{session_id}] init_session: position={position}, difficulty={difficulty}")

    questions = await select_questions(position, difficulty, session_id)

    return {
        "questions": questions,
        "current_index": 0,
        "status": "running",
        "question_scores": [],
        "messages": [],
    }
