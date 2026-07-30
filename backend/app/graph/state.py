"""InterviewState — LangGraph 状态定义（严格按架构文档）"""

from __future__ import annotations
from typing import TypedDict, Optional, Annotated
from operator import add
from app.models.schemas import (
    QuestionItem,
    EvaluationResult,
    QuestionScore,
    InterviewReport,
)


class Message(TypedDict):
    role: str  # "interviewer" | "user" | "system"
    content: str
    message_type: str  # "question" | "followup" | "answer" | "score"
    question_index: int
    followup_round: int


class InterviewState(TypedDict):
    # 会话元信息
    session_id: str
    position: str  # "ai_agent" | "java_backend"
    difficulty: str  # "junior" | "mid" | "senior"
    status: str  # "running" | "completed" | "interrupted"

    # 题目序列（面试开始时一次性生成）
    questions: list[dict]  # 8 题有序列表（QuestionItem 的 dict 形式）
    current_index: int  # 当前第几题（0-based）

    # 当前题目交互
    current_question: dict  # 当前题目（QuestionItem dict）
    user_answer: str  # 用户本轮回答
    followup_count: int  # 当前题已追问次数（0/1/2）
    conversation: list[dict]  # 当前题的对话上下文

    # 评估结果
    evaluation: dict  # EvaluationResult dict
    question_scores: list[dict]  # 已完成题目的评分列表

    # 报告
    report: Optional[dict]  # InterviewReport dict

    # 消息流（用于 SSE 推送和持久化）
    messages: Annotated[list[dict], add]  # 累积所有消息
