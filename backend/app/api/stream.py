"""SSE 流式路由 — GET /sessions/{id}/stream"""

import json
import asyncio
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.graph.workflow import get_graph

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sessions", tags=["stream"])

# 轮询间隔（秒）— 缩短以保证响应及时性
_POLL_INTERVAL = 2
# 逐字推送的 chunk 大小和延迟
_TOKEN_CHUNK_SIZE = 4
_TOKEN_DELAY = 0.03


@router.get("/{session_id}/stream")
async def stream_session(session_id: str, last_event_id: str = Query(None)):
    """SSE 端点 — 流式推送面试官消息。

    事件类型：question, score, question_change, report, error, heartbeat
    新消息以逐 token 方式推送（打字机效果），历史消息完整推送。
    """
    graph = await get_graph()
    config = {"configurable": {"thread_id": session_id}}

    async def event_generator():
        event_counter = 0

        # 获取当前状态，推送当前题目信息
        state_snapshot = await graph.aget_state(config)
        if state_snapshot is None or state_snapshot.values is None:
            yield _format_sse("error", {"code": 1002, "message": "session not found"}, event_counter)
            return

        state = state_snapshot.values

        # 推送当前已有的消息（用于断线重连恢复 — 完整推送，无动画）
        messages = state.get("messages", [])
        for msg in messages:
            event_counter += 1
            if msg.get("message_type") in ("question", "followup"):
                yield _format_sse("question", {
                    "type": "done",
                    "msg_id": msg.get("msg_id", ""),
                    "content": msg.get("content", ""),
                    "message_type": msg.get("message_type", "question"),
                    "question_index": msg.get("question_index", 0),
                    "followup_round": msg.get("followup_round", 0),
                }, event_counter)
            elif msg.get("message_type") == "score":
                yield _format_sse("score", msg.get("score_data", msg.get("score", {})), event_counter)

        # 如果面试已结束，推送报告
        if state.get("report"):
            event_counter += 1
            yield _format_sse("report", state["report"], event_counter)
            return

        # 轮询等待新事件
        max_wait = 300  # 最多等 5 分钟
        waited = 0
        heartbeat_counter = 0

        while waited < max_wait:
            await asyncio.sleep(_POLL_INTERVAL)
            waited += _POLL_INTERVAL
            heartbeat_counter += 1

            # 检查状态是否有变化
            new_snapshot = await graph.aget_state(config)
            if new_snapshot and new_snapshot.values:
                new_state = new_snapshot.values
                new_messages = new_state.get("messages", [])

                # 推送新消息（逐 token 流式）
                if len(new_messages) > len(messages):
                    for msg in new_messages[len(messages):]:
                        if msg.get("message_type") in ("question", "followup"):
                            # 逐字推送 → 打字机效果
                            content = msg.get("content", "")
                            msg_id = msg.get("msg_id", "")
                            for i in range(0, len(content), _TOKEN_CHUNK_SIZE):
                                event_counter += 1
                                chunk = content[i:i + _TOKEN_CHUNK_SIZE]
                                yield _format_sse("question", {
                                    "type": "token",
                                    "msg_id": msg_id,
                                    "content": chunk,
                                }, event_counter)
                                await asyncio.sleep(_TOKEN_DELAY)

                            # 流式结束信号
                            event_counter += 1
                            yield _format_sse("question", {
                                "type": "done",
                                "msg_id": msg_id,
                                "content": content,
                                "message_type": msg.get("message_type", "question"),
                                "question_index": msg.get("question_index", 0),
                                "followup_round": msg.get("followup_round", 0),
                            }, event_counter)

                        elif msg.get("message_type") == "score":
                            event_counter += 1
                            yield _format_sse("score", msg.get("score_data", msg.get("score", {})), event_counter)

                        # 题目切换信号
                        if msg.get("message_type") == "question" and msg.get("followup_round", 0) == 0:
                            event_counter += 1
                            scores = new_state.get("question_scores", [])
                            yield _format_sse("question_change", {
                                "from_index": msg.get("question_index", 0) - 1,
                                "to_index": msg.get("question_index", 0),
                                "completed": len(scores),
                                "total": len(new_state.get("questions", [])),
                                "stats": {
                                    "average_score": round(sum(s["total"] for s in scores) / len(scores), 1) if scores else 0,
                                    "total_followups": sum(s.get("followup_used", 0) for s in scores),
                                    "elapsed_seconds": 0,
                                    "estimated_remaining_minutes": max(0, (len(new_state.get("questions", [])) - msg.get("question_index", 0)) * 4),
                                },
                            }, event_counter)

                    messages = new_messages

                # 报告生成
                if new_state.get("report"):
                    event_counter += 1
                    yield _format_sse("report", new_state["report"], event_counter)
                    return

            # 每 5 轮（~10s）发一次心跳保活
            if heartbeat_counter % 5 == 0:
                event_counter += 1
                yield _format_sse("heartbeat", {"ts": int(datetime.now(timezone.utc).timestamp())}, event_counter)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _format_sse(event: str, data: dict, event_id: int) -> str:
    """格式化 SSE 消息"""
    return f"id: evt_{event_id:04d}\nevent: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
