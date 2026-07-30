"""LangGraph StateGraph 组装 — 节点 + 条件边 + checkpointer"""

import logging
from pathlib import Path
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.graph.state import InterviewState
from app.graph.conditions import should_followup, next_or_end
from app.graph.nodes.init_session import init_session
from app.graph.nodes.present_question import present_question
from app.graph.nodes.wait_for_answer import wait_for_answer
from app.graph.nodes.evaluate_answer import evaluate_answer
from app.graph.nodes.ask_followup import ask_followup
from app.graph.nodes.score_question import score_question
from app.graph.nodes.advance_or_end import advance_or_end
from app.graph.nodes.generate_report import generate_report
from app.config import settings

logger = logging.getLogger(__name__)

# ─── 图实例缓存 ─────────────────────────────────────────

_compiled_graph = None
_checkpointer = None
_db_conn = None


def build_graph() -> StateGraph:
    """构建面试状态图（严格按架构文档的节点和条件边）"""
    workflow = StateGraph(InterviewState)

    # 添加节点
    workflow.add_node("init_session", init_session)
    workflow.add_node("present_question", present_question)
    workflow.add_node("wait_for_answer", wait_for_answer)
    workflow.add_node("evaluate_answer", evaluate_answer)
    workflow.add_node("ask_followup", ask_followup)
    workflow.add_node("score_question", score_question)
    workflow.add_node("advance_or_end", advance_or_end)
    workflow.add_node("generate_report", generate_report)

    # 边：线性流转
    workflow.set_entry_point("init_session")
    workflow.add_edge("init_session", "present_question")
    workflow.add_edge("present_question", "wait_for_answer")
    workflow.add_edge("wait_for_answer", "evaluate_answer")

    # 条件边 1：评估后 → 追问 or 评分
    workflow.add_conditional_edges(
        "evaluate_answer",
        should_followup,
        {
            "ask_followup": "ask_followup",
            "score_question": "score_question",
        },
    )

    # 追问后 → 再次等待回答
    workflow.add_edge("ask_followup", "wait_for_answer")

    # 评分后 → 前进或结束
    workflow.add_edge("score_question", "advance_or_end")

    # 条件边 2：前进 → 下一题 or 生成报告
    workflow.add_conditional_edges(
        "advance_or_end",
        next_or_end,
        {
            "present_question": "present_question",
            "generate_report": "generate_report",
        },
    )

    # 报告生成 → 结束
    workflow.add_edge("generate_report", END)

    return workflow


async def get_graph():
    """获取编译后的图实例（带 SQLite checkpointer）"""
    global _compiled_graph, _checkpointer, _db_conn
    if _compiled_graph is None:
        import aiosqlite
        db_path = str(settings.db_abs_path)
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        _db_conn = await aiosqlite.connect(db_path)
        _checkpointer = AsyncSqliteSaver(_db_conn)
        await _checkpointer.setup()
        workflow = build_graph()
        _compiled_graph = workflow.compile(checkpointer=_checkpointer)
        logger.info(f"LangGraph compiled with checkpointer: {db_path}")
    return _compiled_graph


async def get_graph_for_test(checkpointer=None):
    """测试用：允许注入自定义 checkpointer"""
    workflow = build_graph()
    return workflow.compile(checkpointer=checkpointer)


async def reset_graph():
    """重置图缓存（测试用）"""
    global _compiled_graph, _checkpointer, _db_conn
    if _db_conn:
        await _db_conn.close()
    _compiled_graph = None
    _checkpointer = None
    _db_conn = None
