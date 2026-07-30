"""会话管理路由 — POST /sessions, GET /sessions, GET /sessions/{id}/state,
POST /sessions/{id}/end, GET /sessions/{id}/report, GET /sessions/{id}/messages"""

import uuid
import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Query
from langgraph.types import Command

from app.models.schemas import CreateSessionRequest, ApiResponse
from app.models.db import get_db
from app.graph.workflow import get_graph

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.post("", response_model=ApiResponse)
async def create_session(req: CreateSessionRequest):
    """创建面试会话，触发 init_session + present_question"""
    session_id = f"interview_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc).isoformat()

    # 写入 sessions 表
    db = await get_db()
    try:
        await db.execute(
            "INSERT INTO sessions (id, position, difficulty, status, created_at) VALUES (?, ?, ?, ?, ?)",
            (session_id, req.position, req.difficulty, "running", now),
        )
        await db.commit()
    finally:
        await db.close()

    # 启动 LangGraph 图（init_session → present_question → wait_for_answer interrupt）
    graph = await get_graph()
    config = {"configurable": {"thread_id": session_id}}

    initial_state = {
        "session_id": session_id,
        "position": req.position,
        "difficulty": req.difficulty,
        "status": "running",
        "questions": [],
        "current_index": 0,
        "current_question": {},
        "user_answer": "",
        "followup_count": 0,
        "conversation": [],
        "evaluation": {},
        "question_scores": [],
        "report": None,
        "messages": [],
    }

    # invoke 会执行到第一个 interrupt 点（wait_for_answer）后暂停
    await graph.ainvoke(initial_state, config)

    return ApiResponse(data={
        "session_id": session_id,
        "position": req.position,
        "difficulty": req.difficulty,
        "status": "running",
        "total_questions": 8,
        "created_at": now,
    })


@router.get("", response_model=ApiResponse)
async def list_sessions(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    """获取历史会话列表"""
    db = await get_db()
    try:
        cursor = await db.execute("SELECT COUNT(*) FROM sessions")
        row = await cursor.fetchone()
        total = row[0]

        cursor = await db.execute(
            "SELECT id, position, difficulty, status, created_at, finished_at FROM sessions ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        )
        rows = await cursor.fetchall()
    finally:
        await db.close()

    sessions = []
    for row in rows:
        # 获取该会话的分数和答题数
        db2 = await get_db()
        try:
            cursor2 = await db2.execute(
                "SELECT total_score FROM reports WHERE session_id = ?", (row[0],)
            )
            report_row = await cursor2.fetchone()

            cursor2 = await db2.execute(
                "SELECT COUNT(DISTINCT question_index) FROM answers WHERE session_id = ?", (row[0],)
            )
            ans_row = await cursor2.fetchone()
        finally:
            await db2.close()

        # 计算时长
        duration = None
        if row[5]:  # finished_at
            try:
                start = datetime.fromisoformat(row[4])
                end = datetime.fromisoformat(row[5])
                duration = int((end - start).total_seconds())
            except (ValueError, TypeError):
                pass

        sessions.append({
            "session_id": row[0],
            "position": row[1],
            "difficulty": row[2],
            "status": row[3],
            "total_score": report_row[0] if report_row else None,
            "questions_answered": ans_row[0] if ans_row else 0,
            "total_questions": 8,
            "duration_seconds": duration,
            "created_at": row[4],
        })

    return ApiResponse(data={"total": total, "sessions": sessions})


@router.get("/{session_id}/state", response_model=ApiResponse)
async def get_session_state(session_id: str):
    """获取面试当前进度（从 LangGraph checkpointer 读取 State）"""
    graph = await get_graph()
    config = {"configurable": {"thread_id": session_id}}

    state_snapshot = await graph.aget_state(config)
    if state_snapshot is None or state_snapshot.values is None:
        return ApiResponse(code=1002, message="session not found", data=None)

    state = state_snapshot.values

    # 判断 phase
    phase = "finished"
    if state.get("status") == "running":
        # 检查是否在 interrupt 点
        if state_snapshot.next:
            phase = "awaiting_answer"
        else:
            phase = "processing"

    # 构造 completed_questions
    completed_questions = []
    for qs in state.get("question_scores", []):
        completed_questions.append({
            "index": qs["question_index"],
            "question_id": qs["question_id"],
            "text": qs.get("text", ""),
            "score": qs["total"],
            "followup_used": qs.get("followup_used", 0),
        })

    # 计算统计
    scores = [qs["total"] for qs in state.get("question_scores", [])]
    avg_score = round(sum(scores) / len(scores), 1) if scores else 0
    total_followups = sum(qs.get("followup_used", 0) for qs in state.get("question_scores", []))

    current_q = state.get("current_question", {})

    data = {
        "session_id": session_id,
        "position": state.get("position", ""),
        "difficulty": state.get("difficulty", ""),
        "status": state.get("status", "running"),
        "phase": phase,
        "current_index": state.get("current_index", 0),
        "total_questions": len(state.get("questions", [])),
        "current_question": {
            "index": state.get("current_index", 0),
            "question_id": current_q.get("id", ""),
            "text": current_q.get("question", ""),
            "dimension": current_q.get("dimension", ""),
        } if current_q else None,
        "followup_count": state.get("followup_count", 0),
        "completed_questions": completed_questions,
        "stats": {
            "average_score": avg_score,
            "total_followups": total_followups,
            "elapsed_seconds": 0,  # 前端本地计时，恢复时由前端计算
            "estimated_remaining_minutes": max(0, (len(state.get("questions", [])) - state.get("current_index", 0)) * 4),
        },
        "created_at": "",
    }

    # 从 DB 补充 created_at
    db = await get_db()
    try:
        cursor = await db.execute("SELECT created_at FROM sessions WHERE id = ?", (session_id,))
        row = await cursor.fetchone()
        if row:
            data["created_at"] = row[0]
        else:
            return ApiResponse(code=1002, message="session not found", data=None)
    finally:
        await db.close()

    return ApiResponse(data=data)


@router.post("/{session_id}/end", response_model=ApiResponse)
async def end_session(session_id: str):
    """主动结束面试，生成部分报告"""
    graph = await get_graph()
    config = {"configurable": {"thread_id": session_id}}

    state_snapshot = await graph.aget_state(config)
    if state_snapshot is None or state_snapshot.values is None:
        return ApiResponse(code=1002, message="session not found", data=None)

    state = state_snapshot.values
    if state.get("status") in ("completed", "interrupted"):
        return ApiResponse(code=1003, message="session already completed", data=None)

    # 强制生成部分报告：直接调用 generate_report 逻辑
    from app.graph.nodes.generate_report import generate_report as gen_report_node
    result = await gen_report_node(state)

    report = result.get("report", {})
    questions_answered = report.get("questions_answered", 0)
    total_questions = report.get("total_questions", 8)

    # 更新 DB
    now = datetime.now(timezone.utc).isoformat()
    db = await get_db()
    try:
        await db.execute(
            "UPDATE sessions SET status = ?, finished_at = ? WHERE id = ?",
            ("interrupted", now, session_id),
        )
        # 写入报告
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
                0,
                now,
            ),
        )
        await db.commit()
    finally:
        await db.close()

    return ApiResponse(data={
        "session_id": session_id,
        "status": "interrupted",
        "questions_answered": questions_answered,
        "total_questions": total_questions,
        "report_available": True,
    })


@router.get("/{session_id}/report", response_model=ApiResponse)
async def get_report(session_id: str):
    """获取面试报告"""
    db = await get_db()
    try:
        cursor = await db.execute(
            """SELECT total_score, dim_knowledge, dim_depth, dim_practice, dim_expression,
                      suggestions, summary, completed FROM reports WHERE session_id = ?""",
            (session_id,),
        )
        report_row = await cursor.fetchone()

        if not report_row:
            return ApiResponse(code=1005, message="report not available, session still running", data=None)

        # 获取会话信息
        cursor = await db.execute(
            "SELECT position, difficulty, status, created_at, finished_at FROM sessions WHERE id = ?",
            (session_id,),
        )
        session_row = await cursor.fetchone()

        # 获取逐题评分
        cursor = await db.execute(
            "SELECT question_index, knowledge, depth, practice, expression, total, comment, followup_used FROM scores WHERE session_id = ? ORDER BY question_index",
            (session_id,),
        )
        score_rows = await cursor.fetchall()
    finally:
        await db.close()

    # 从 LangGraph state 获取完整报告（含 question_scores 详情）
    graph = await get_graph()
    config = {"configurable": {"thread_id": session_id}}
    state_snapshot = await graph.aget_state(config)

    question_scores = []
    if state_snapshot and state_snapshot.values:
        question_scores = state_snapshot.values.get("question_scores", [])

    # 计算时长
    duration = None
    if session_row and session_row[4]:
        try:
            start = datetime.fromisoformat(session_row[3])
            end = datetime.fromisoformat(session_row[4])
            duration = int((end - start).total_seconds())
        except (ValueError, TypeError):
            pass

    suggestions = json.loads(report_row[5]) if report_row[5] else []

    data = {
        "session_id": session_id,
        "position": session_row[0] if session_row else "",
        "difficulty": session_row[1] if session_row else "",
        "status": session_row[2] if session_row else "",
        "total_score": report_row[0],
        "grade": _score_to_grade(report_row[0]),
        "dimensions": {
            "knowledge": report_row[1],
            "depth": report_row[2],
            "practice": report_row[3],
            "expression": report_row[4],
        },
        "completed": bool(report_row[7]),
        "questions_answered": len(score_rows),
        "total_questions": 8,
        "duration_seconds": duration,
        "created_at": session_row[3] if session_row else "",
        "finished_at": session_row[4] if session_row else "",
        "question_scores": question_scores,
        "suggestions": suggestions,
        "summary": report_row[6],
    }

    return ApiResponse(data=data)


@router.get("/{session_id}/messages", response_model=ApiResponse)
async def get_messages(session_id: str):
    """获取完整对话记录"""
    db = await get_db()
    try:
        cursor = await db.execute(
            "SELECT msg_id, role, message_type, question_index, followup_round, content, score_json, created_at FROM messages WHERE session_id = ? ORDER BY id",
            (session_id,),
        )
        rows = await cursor.fetchall()
    finally:
        await db.close()

    if not rows:
        # 尝试从 LangGraph state 获取
        graph = await get_graph()
        config = {"configurable": {"thread_id": session_id}}
        state_snapshot = await graph.aget_state(config)
        if state_snapshot and state_snapshot.values:
            messages = state_snapshot.values.get("messages", [])
            return ApiResponse(data={"session_id": session_id, "messages": messages})
        return ApiResponse(code=1002, message="session not found", data=None)

    messages = []
    for row in rows:
        msg = {
            "msg_id": row[0],
            "role": row[1],
            "message_type": row[2],
            "question_index": row[3],
            "followup_round": row[4],
            "content": row[5],
            "created_at": row[7],
        }
        if row[6]:
            msg["score"] = json.loads(row[6])
        messages.append(msg)

    return ApiResponse(data={"session_id": session_id, "messages": messages})


def _score_to_grade(score: float) -> str:
    if score >= 8.5:
        return "优秀"
    elif score >= 7.0:
        return "良好"
    elif score >= 5.5:
        return "一般"
    else:
        return "待提升"
