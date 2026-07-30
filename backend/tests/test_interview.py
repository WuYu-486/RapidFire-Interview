"""完整面试流程集成测试 — 模拟三场面试（好回答/差回答/答非所问）

通过 mock LLM 调用，验证：
1. 状态机流转正确（init → present → wait → evaluate → score/followup → advance → report）
2. 追问逻辑正确（sufficient 不追问，shallow 追问，wrong 追问 1 次后放弃）
3. API 契约正确（响应格式、错误码、字段完整性）
4. 报告生成正确（四维度分、建议、总评）
"""

import os
import sys
import json
import pytest
import asyncio
from unittest.mock import patch, AsyncMock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from httpx import AsyncClient, ASGITransport
from app.main import app
from app.models.db import init_db
from app.models.schemas import EvaluationResult, DimensionScores
from app.config import settings

# ─── 测试用临时数据库 ────────────────────────────────────

TEST_DB_PATH = Path(__file__).resolve().parent / "test_rapidfire.db"


@pytest.fixture(autouse=True)
async def setup_test_env(monkeypatch):
    """每个测试前设置独立数据库并重置图缓存"""
    from app.graph.workflow import reset_graph

    monkeypatch.setattr(settings, "db_path", str(TEST_DB_PATH))
    await reset_graph()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    for suffix in ("-wal", "-shm"):
        p = TEST_DB_PATH.with_suffix(f".db{suffix}")
        if p.exists():
            p.unlink()
    yield
    await reset_graph()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


# ─── Mock 工具 ──────────────────────────────────────────

def make_evaluation(decision: str, correctness: str = "correct", depth: str = "deep") -> EvaluationResult:
    return EvaluationResult(
        correctness=correctness,
        depth_level=depth,
        completeness="complete" if decision == "sufficient" else "partial",
        decision=decision,
        reasoning=f"测试: {decision}",
        followup_hint="请深入解释底层原理" if decision != "sufficient" else "",
    )


class FakeScoreOutput:
    def __init__(self, knowledge=8, depth=8, practice=8, expression=8, comment="回答良好", dimension_tag="基础知识"):
        self.knowledge = knowledge
        self.depth = depth
        self.practice = practice
        self.expression = expression
        self.comment = comment
        self.dimension_tag = dimension_tag


class FakeReportOutput:
    def __init__(self, total_score=7.5, grade="良好", suggestions=None, summary="测试总评"):
        self.total_score = total_score
        self.grade = grade
        self.dimensions = DimensionScores(knowledge=8, depth=7, practice=7, expression=8)
        self.suggestions = suggestions or ["建议1", "建议2", "建议3"]
        self.summary = summary


# 所有 LLM mock 的上下文管理器
def mock_all_llm(eval_result=None, score_output=None, report_output=None, followup_text="能深入说说吗？"):
    """返回一个包含所有 LLM mock 的 dict，用于 patch.multiple"""
    return {
        "eval": AsyncMock(return_value=eval_result or make_evaluation("sufficient")),
        "score": AsyncMock(return_value=score_output or FakeScoreOutput()),
        "report": AsyncMock(return_value=report_output or FakeReportOutput()),
        "followup": AsyncMock(return_value=followup_text),
        "chat": AsyncMock(return_value='[{"id":"gen_1","question":"补充题1","dimension":"原理深度","difficulty":"advanced","topic":"综合","keywords":[],"reference_points":["a","b"]},{"id":"gen_2","question":"补充题2","dimension":"实战经验","difficulty":"advanced","topic":"综合","keywords":[],"reference_points":["a","b"]}]'),
    }


# ─── 场景 1：好回答（充分回答，不触发追问，高分） ─────────

@pytest.mark.asyncio
async def test_full_interview_good_answers(client):
    """8 题全部回答充分，无追问，高分"""
    await init_db()

    mocks = mock_all_llm(
        eval_result=make_evaluation("sufficient"),
        score_output=FakeScoreOutput(knowledge=9, depth=9, practice=8, expression=9, comment="回答全面", dimension_tag="基础知识"),
        report_output=FakeReportOutput(total_score=8.8, grade="优秀", summary="基础扎实"),
    )

    with patch("app.graph.nodes.evaluate_answer.chat_structured", mocks["eval"]), \
         patch("app.graph.nodes.score_question.chat_structured", mocks["score"]), \
         patch("app.graph.nodes.generate_report.chat_structured", mocks["report"]), \
         patch("app.graph.nodes.ask_followup.chat", mocks["followup"]), \
         patch("app.services.question_selector.chat", mocks["chat"]):

        # 创建会话
        resp = await client.post("/api/sessions", json={"position": "ai_agent", "difficulty": "mid"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["code"] == 0
        session_id = data["data"]["session_id"]
        assert session_id.startswith("interview_")
        assert data["data"]["total_questions"] == 8

        # 获取状态
        resp = await client.get(f"/api/sessions/{session_id}/state")
        state = resp.json()["data"]
        assert state["phase"] == "awaiting_answer"
        assert state["current_index"] == 0

        # 逐题回答
        for i in range(8):
            resp = await client.post(f"/api/sessions/{session_id}/answer", json={"answer": f"详细回答第{i+1}题"})
            assert resp.status_code == 200
            assert resp.json()["code"] == 0
            assert resp.json()["data"]["question_index"] == i

        # 验证调用次数
        assert mocks["eval"].call_count == 8
        assert mocks["score"].call_count == 8
        assert mocks["report"].call_count == 1
        assert mocks["followup"].call_count == 0  # 无追问

        # 获取报告
        resp = await client.get(f"/api/sessions/{session_id}/report")
        report = resp.json()["data"]
        assert report["total_score"] == 8.8
        assert report["grade"] == "优秀"
        assert report["completed"] is True

        # 历史列表
        resp = await client.get("/api/sessions")
        assert resp.json()["data"]["total"] >= 1


# ─── 场景 2：差回答（浅回答，触发追问） ───────────────────

@pytest.mark.asyncio
async def test_full_interview_shallow_answers(client):
    """每题首次回答浅 → 追问 1 次 → 补充回答充分 → 评分"""
    await init_db()

    call_count = {"n": 0}

    async def eval_side_effect(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] % 2 == 1:
            return make_evaluation("shallow", depth="shallow")
        return make_evaluation("sufficient")

    mocks = mock_all_llm(
        score_output=FakeScoreOutput(knowledge=7, depth=6, practice=6, expression=7, comment="深度不够", dimension_tag="原理深度"),
        report_output=FakeReportOutput(total_score=6.8, grade="一般"),
        followup_text="能说说底层实现吗？",
    )
    mocks["eval"] = AsyncMock(side_effect=eval_side_effect)

    with patch("app.graph.nodes.evaluate_answer.chat_structured", mocks["eval"]), \
         patch("app.graph.nodes.score_question.chat_structured", mocks["score"]), \
         patch("app.graph.nodes.generate_report.chat_structured", mocks["report"]), \
         patch("app.graph.nodes.ask_followup.chat", mocks["followup"]), \
         patch("app.services.question_selector.chat", mocks["chat"]):

        resp = await client.post("/api/sessions", json={"position": "ai_agent", "difficulty": "mid"})
        session_id = resp.json()["data"]["session_id"]

        for i in range(8):
            # 首次回答（浅）→ 触发追问
            resp = await client.post(f"/api/sessions/{session_id}/answer", json={"answer": f"简单回答{i+1}"})
            assert resp.status_code == 200
            # 追问后回答（充分）→ 评分
            resp = await client.post(f"/api/sessions/{session_id}/answer", json={"answer": f"补充回答{i+1}"})
            assert resp.status_code == 200

        assert mocks["eval"].call_count == 16  # 8题 × 2次
        assert mocks["followup"].call_count == 8
        assert mocks["score"].call_count == 8

        resp = await client.get(f"/api/sessions/{session_id}/report")
        assert resp.json()["data"]["total_score"] == 6.8


# ─── 场景 3：答非所问（wrong → 追问 1 次 → 仍 wrong → 放弃） ─

@pytest.mark.asyncio
async def test_full_interview_wrong_answers(client):
    """完全错误 → 追问 1 次 → 仍错 → 放弃评分（条件边：wrong + count>=1）"""
    await init_db()

    mocks = mock_all_llm(
        eval_result=make_evaluation("wrong", correctness="wrong", depth="none"),
        score_output=FakeScoreOutput(knowledge=3, depth=2, practice=2, expression=4, comment="答非所问", dimension_tag="基础知识"),
        report_output=FakeReportOutput(total_score=3.2, grade="待提升"),
        followup_text="你的回答偏离了主题，能重新想想吗？",
    )

    with patch("app.graph.nodes.evaluate_answer.chat_structured", mocks["eval"]), \
         patch("app.graph.nodes.score_question.chat_structured", mocks["score"]), \
         patch("app.graph.nodes.generate_report.chat_structured", mocks["report"]), \
         patch("app.graph.nodes.ask_followup.chat", mocks["followup"]), \
         patch("app.services.question_selector.chat", mocks["chat"]):

        resp = await client.post("/api/sessions", json={"position": "ai_agent", "difficulty": "junior"})
        session_id = resp.json()["data"]["session_id"]

        for i in range(8):
            # 首次回答（错）→ 追问
            resp = await client.post(f"/api/sessions/{session_id}/answer", json={"answer": "完全无关的回答"})
            assert resp.status_code == 200
            # 追问后（仍错）→ wrong + count>=1 → 直接评分
            resp = await client.post(f"/api/sessions/{session_id}/answer", json={"answer": "还是不知道"})
            assert resp.status_code == 200

        assert mocks["eval"].call_count == 16
        assert mocks["followup"].call_count == 8  # 每题只追问 1 次
        assert mocks["score"].call_count == 8

        resp = await client.get(f"/api/sessions/{session_id}/report")
        report = resp.json()["data"]
        assert report["total_score"] == 3.2
        assert report["grade"] == "待提升"


# ─── API 契约测试 ───────────────────────────────────────

@pytest.mark.asyncio
async def test_api_validation_errors(client):
    """参数校验和错误码"""
    await init_db()

    # 无效 position
    resp = await client.post("/api/sessions", json={"position": "invalid", "difficulty": "mid"})
    assert resp.status_code == 422

    # 无效 difficulty
    resp = await client.post("/api/sessions", json={"position": "ai_agent", "difficulty": "expert"})
    assert resp.status_code == 422

    # 不存在的会话
    resp = await client.post("/api/sessions/nonexistent/answer", json={"answer": "test"})
    assert resp.json()["code"] == 1002

    resp = await client.get("/api/sessions/nonexistent/state")
    assert resp.json()["code"] == 1002


@pytest.mark.asyncio
async def test_api_response_format(client):
    """统一响应格式"""
    await init_db()
    resp = await client.get("/api/sessions")
    data = resp.json()
    assert data["code"] == 0
    assert data["message"] == "success"
    assert "data" in data


@pytest.mark.asyncio
async def test_session_end_early(client):
    """答 3 题后主动结束 → 部分报告"""
    await init_db()

    mocks = mock_all_llm()

    with patch("app.graph.nodes.evaluate_answer.chat_structured", mocks["eval"]), \
         patch("app.graph.nodes.score_question.chat_structured", mocks["score"]), \
         patch("app.graph.nodes.generate_report.chat_structured", mocks["report"]), \
         patch("app.graph.nodes.ask_followup.chat", mocks["followup"]), \
         patch("app.services.question_selector.chat", mocks["chat"]):

        resp = await client.post("/api/sessions", json={"position": "ai_agent", "difficulty": "senior"})
        session_id = resp.json()["data"]["session_id"]

        for i in range(3):
            await client.post(f"/api/sessions/{session_id}/answer", json={"answer": f"回答{i+1}"})

        # 主动结束
        resp = await client.post(f"/api/sessions/{session_id}/end")
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["status"] == "interrupted"
        assert data["data"]["questions_answered"] == 3
        assert data["data"]["report_available"] is True

        # 结束后不能再答
        resp = await client.post(f"/api/sessions/{session_id}/answer", json={"answer": "late"})
        assert resp.json()["code"] in (1003, 1004)


@pytest.mark.asyncio
async def test_messages_endpoint(client):
    """对话记录接口"""
    await init_db()

    mocks = mock_all_llm()

    with patch("app.graph.nodes.evaluate_answer.chat_structured", mocks["eval"]), \
         patch("app.graph.nodes.score_question.chat_structured", mocks["score"]), \
         patch("app.graph.nodes.generate_report.chat_structured", mocks["report"]), \
         patch("app.graph.nodes.ask_followup.chat", mocks["followup"]), \
         patch("app.services.question_selector.chat", mocks["chat"]):

        resp = await client.post("/api/sessions", json={"position": "ai_agent", "difficulty": "mid"})
        session_id = resp.json()["data"]["session_id"]

        await client.post(f"/api/sessions/{session_id}/answer", json={"answer": "我的回答"})

        resp = await client.get(f"/api/sessions/{session_id}/messages")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["session_id"] == session_id
        assert len(data["messages"]) >= 2


# ─── 条件边单元测试 ─────────────────────────────────────

def test_condition_should_followup():
    from app.graph.conditions import should_followup

    assert should_followup({"evaluation": {"decision": "sufficient"}, "followup_count": 0}) == "score_question"
    assert should_followup({"evaluation": {"decision": "shallow"}, "followup_count": 0}) == "ask_followup"
    assert should_followup({"evaluation": {"decision": "shallow"}, "followup_count": 2}) == "score_question"
    assert should_followup({"evaluation": {"decision": "wrong"}, "followup_count": 0}) == "ask_followup"
    assert should_followup({"evaluation": {"decision": "wrong"}, "followup_count": 1}) == "score_question"
    assert should_followup({"evaluation": {"decision": "partial_wrong"}, "followup_count": 0}) == "ask_followup"


def test_condition_next_or_end():
    from app.graph.conditions import next_or_end

    assert next_or_end({"current_index": 3, "questions": [{}] * 8}) == "present_question"
    assert next_or_end({"current_index": 8, "questions": [{}] * 8}) == "generate_report"
    assert next_or_end({"current_index": 7, "questions": [{}] * 8}) == "present_question"
