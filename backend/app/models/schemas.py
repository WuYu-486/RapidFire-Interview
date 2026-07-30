"""Pydantic 数据模型 — 对应架构文档中的结构化输出 schema"""

from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field


# ─── 题库 ───────────────────────────────────────────────

class QuestionItem(BaseModel):
    id: str
    question: str
    dimension: str
    difficulty: str  # "basic" | "intermediate" | "advanced"
    topic: str = ""
    keywords: list[str] = Field(default_factory=list)
    reference_points: list[str] = Field(default_factory=list)


# ─── 评分 ───────────────────────────────────────────────

class DimensionScores(BaseModel):
    knowledge: int = Field(ge=0, le=10, description="基础知识")
    depth: int = Field(ge=0, le=10, description="原理深度")
    practice: int = Field(ge=0, le=10, description="实战经验")
    expression: int = Field(ge=0, le=10, description="表达逻辑")


class QuestionScore(BaseModel):
    question_index: int
    question_id: str
    text: str = ""
    dimensions: DimensionScores
    total: float
    comment: str
    followup_used: int = 0
    dimension_tag: str = ""


# ─── 评估（追问决策用） ─────────────────────────────────

class EvaluationResult(BaseModel):
    correctness: str = Field(description="correct | partial | wrong")
    depth_level: str = Field(description="deep | shallow | none")
    completeness: str = Field(description="complete | partial | missing")
    decision: str = Field(description="sufficient | shallow | partial_wrong | wrong")
    reasoning: str = Field(default="", description="评估理由（内部用，不展示给用户）")
    followup_hint: str = Field(default="", description="如需追问，给出追问方向提示")


# ─── 报告 ───────────────────────────────────────────────

class InterviewReport(BaseModel):
    total_score: float
    grade: str
    dimensions: DimensionScores
    question_scores: list[QuestionScore] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    summary: str = ""
    completed: bool = True
    questions_answered: int = 8
    total_questions: int = 8


# ─── API 请求/响应 ──────────────────────────────────────

class CreateSessionRequest(BaseModel):
    position: str = Field(pattern=r"^(ai_agent|java_backend)$")
    difficulty: str = Field(pattern=r"^(junior|mid|senior)$")


class SubmitAnswerRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=10000)


class ApiResponse(BaseModel):
    code: int = 0
    message: str = "success"
    data: Optional[dict | list | None] = None
