"""回答提交路由 — POST /sessions/{id}/answer"""

import json
import uuid
import logging
from datetime import datetime, timezone

from fastapi import APIRouter

from app.models.schemas import SubmitAnswerRequest, ApiResponse
from app.models.db import get_db
from app.graph.workflow import get_graph

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sessions", tags=["answers"])


@router.post("/{session_id}/answer", response_model=ApiResponse)
async def submit_answer(session_id: str, req: SubmitAnswerRequest):
    """提交用户回答，触发 LangGraph resume → evaluate → 后续流转"""
    # 先检查 DB 中会话是否存在及状态
    db = await get_db()
    try:
        cursor = await db.execute("SELECT status FROM sessions WHERE id = ?", (session_id,))
        session_row = await cursor.fetchone()
    finally:
        await db.close()

    if not session_row:
        return ApiResponse(code=1002, message="session not found", data=None)
    if session_row[0] in ("completed", "interrupted"):
        return ApiResponse(code=1003, message="session already completed", data=None)

    graph = await get_graph()
    config = {"configurable": {"thread_id": session_id}}

    # 检查图状态
    state_snapshot = await graph.aget_state(config)
    if state_snapshot is None or state_snapshot.values is None:
        return ApiResponse(code=1002, message="session not found", data=None)

    state = state_snapshot.values

    # 检查是否在 interrupt 点（等待回答）
    if not state_snapshot.next:
        return ApiResponse(code=1004, message="session is not awaiting answer, current phase: processing", data=None)

    now = datetime.now(timezone.utc).isoformat()
    question_index = state.get("current_index", 0)
    followup_round = state.get("followup_count", 0)
    current_question = state.get("current_question", {})

    # 记录回答到 DB
    db = await get_db()
    try:
        await db.execute(
            """INSERT INTO answers (session_id, question_index, question_id, question_text, user_answer, followup_round, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (session_id, question_index, current_question.get("id", ""), current_question.get("question", ""), req.answer, followup_round, now),
        )
        await db.commit()
    finally:
        await db.close()

    # 注入用户回答到 State，然后恢复图执行
    # NodeInterrupt 模式：aupdate_state 注入数据 → ainvoke(None) 从断点恢复
    await graph.aupdate_state(config, {"user_answer": req.answer})

    try:
        await graph.ainvoke(None, config)
    except Exception as e:
        logger.error(f"[{session_id}] Graph execution failed: {e}", exc_info=True)
        return ApiResponse(code=2001, message=f"面试官处理异常，请重试: {type(e).__name__}", data=None)

    # 检查执行后的状态，如果面试结束则写入报告
    new_snapshot = await graph.aget_state(config)
    if new_snapshot and new_snapshot.values:
        new_state = new_snapshot.values
        if new_state.get("report") and new_state.get("status") in ("completed", "interrupted"):
            await _save_report_to_db(session_id, new_state)

    # 如果有新的评分产生，写入 scores 表
    await _save_new_scores(session_id, new_snapshot)

    return ApiResponse(
        message="answer received",
        data={
            "received_at": now,
            "question_index": question_index,
            "followup_round": followup_round,
        },
    )


async def _save_report_to_db(session_id: str, state: dict):
    """将报告写入 DB"""
    report = state.get("report", {})
    now = datetime.now(timezone.utc).isoformat()

    db = await get_db()
    try:
        await db.execute(
            "UPDATE sessions SET status = ?, finished_at = ? WHERE id = ?",
            (state.get("status", "completed"), now, session_id),
        )
        await db.execute(
            """INSERT OR REPLACE INTO reports
               (session_id, total_score, dim_knowledge, dim_depth, dim_practice, dim_expression, suggestions, summary, completed, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id,
                report.get("total_score", 0),
                report.get("dimensions", {}).get("knowledge", 0),
                report.get("dimensions", {}).get("depth", 0),
                report.get("dimensions", {}).get("practice", 0),
                report.get("dimensions", {}).get("expression", 0),
                json.dumps(report.get("suggestions", []), ensure_ascii=False),
                report.get("summary", ""),
                1 if report.get("completed") else 0,
                now,
            ),
        )
        await db.commit()
    finally:
        await db.close()


async def _save_new_scores(session_id: str, snapshot):
    """将新产生的评分写入 scores 表"""
    if not snapshot or not snapshot.values:
        return

    question_scores = snapshot.values.get("question_scores", [])
    db = await get_db()
    try:
        for qs in question_scores:
            # 检查是否已存在
            cursor = await db.execute(
                "SELECT id FROM scores WHERE session_id = ? AND question_index = ?",
                (session_id, qs["question_index"]),
            )
            existing = await cursor.fetchone()
            if not existing:
                await db.execute(
                    """INSERT INTO scores (session_id, question_index, knowledge, depth, practice, expression, total, comment, followup_used)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        session_id,
                        qs["question_index"],
                        qs["dimensions"]["knowledge"],
                        qs["dimensions"]["depth"],
                        qs["dimensions"]["practice"],
                        qs["dimensions"]["expression"],
                        qs["total"],
                        qs["comment"],
                        qs.get("followup_used", 0),
                    ),
                )
        await db.commit()
    finally:
        await db.close()
