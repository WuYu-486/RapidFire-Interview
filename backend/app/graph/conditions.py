"""条件边函数 — 代码层面的确定性路由（非 LLM 决策）"""

from app.graph.state import InterviewState


def should_followup(state: InterviewState) -> str:
    """条件边 1：evaluate_answer → ask_followup / score_question

    追问决策逻辑（严格按架构文档）：
    - followup_count >= 2 → 硬约束，不再追问
    - decision == "sufficient" → 回答充分，直接评分
    - decision == "wrong" 且已追问过 1 次 → 不再追问（避免挫败）
    - 其他（shallow / partial_wrong）→ 追问
    """
    evaluation = state.get("evaluation", {})
    followup_count = state.get("followup_count", 0)
    decision = evaluation.get("decision", "sufficient")

    if followup_count >= 2:
        return "score_question"
    if decision == "sufficient":
        return "score_question"
    if decision == "wrong" and followup_count >= 1:
        return "score_question"
    return "ask_followup"


def next_or_end(state: InterviewState) -> str:
    """条件边 2：advance_or_end → present_question / generate_report"""
    current_index = state.get("current_index", 0)
    questions = state.get("questions", [])
    if current_index >= len(questions):
        return "generate_report"
    return "present_question"
