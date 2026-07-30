"""generate_report 节点 — LLM 汇总评分，生成四维度报告"""

import logging
from langchain_core.messages import HumanMessage, SystemMessage
from app.graph.state import InterviewState
from app.llm.client import chat_structured
from app.models.schemas import InterviewReport, DimensionScores, QuestionScore
from app.prompts.report import REPORT_PROMPT
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

_POSITION_LABELS = {"ai_agent": "AI Agent 开发", "java_backend": "Java 后端开发"}
_DIFFICULTY_LABELS = {"junior": "初级", "mid": "中级", "senior": "高级"}


class ReportOutput(BaseModel):
    """LLM 报告输出 schema"""
    total_score: float = Field(ge=0, le=10)
    grade: str
    dimensions: DimensionScores
    suggestions: list[str] = Field(min_length=1, max_length=5)
    summary: str


async def generate_report(state: InterviewState) -> dict:
    """汇总所有题目评分，生成最终报告。"""
    question_scores = state.get("question_scores", [])
    total_questions = len(state.get("questions", []))
    questions_answered = len(question_scores)
    completed = questions_answered >= total_questions

    # 构造评分文本
    scores_text = "\n".join(
        f"Q{qs['question_index'] + 1}（{qs.get('dimension_tag', '')}）: "
        f"总分 {qs['total']}, "
        f"知识 {qs['dimensions']['knowledge']}, "
        f"深度 {qs['dimensions']['depth']}, "
        f"实战 {qs['dimensions']['practice']}, "
        f"表达 {qs['dimensions']['expression']}, "
        f"点评: {qs['comment']}"
        for qs in question_scores
    )

    completion_status = f"已完成全部 {total_questions} 题" if completed else f"面试中断，完成 {questions_answered}/{total_questions} 题"

    prompt = REPORT_PROMPT.format(
        position=_POSITION_LABELS.get(state.get("position", ""), state.get("position", "")),
        difficulty=_DIFFICULTY_LABELS.get(state.get("difficulty", ""), state.get("difficulty", "")),
        completion_status=completion_status,
        question_scores_text=scores_text,
    )

    messages = [
        SystemMessage(content="你是技术面试评估专家，请严格按 JSON schema 输出报告。"),
        HumanMessage(content=prompt),
    ]

    # 带重试的 LLM 调用
    report_output = None
    last_error = None
    for attempt in range(3):
        try:
            report_output = await chat_structured(messages, ReportOutput, temperature=0.3)
            break
        except Exception as e:
            last_error = e
            logger.warning(f"[{state.get('session_id', '?')}] generate_report attempt {attempt + 1} failed: {e}")

    # 如果 LLM 全部失败，使用本地兜底报告
    if report_output is None:
        logger.error(f"[{state.get('session_id', '?')}] generate_report all retries failed, using fallback. Last error: {last_error}")
        report_output = _build_fallback_report(question_scores)

    report = {
        "total_score": report_output.total_score,
        "grade": report_output.grade,
        "dimensions": report_output.dimensions.model_dump(),
        "question_scores": question_scores,
        "suggestions": report_output.suggestions,
        "summary": report_output.summary,
        "completed": completed,
        "questions_answered": questions_answered,
        "total_questions": total_questions,
    }

    logger.info(f"[{state.get('session_id', '?')}] generate_report: total={report_output.total_score}, grade={report_output.grade}")

    return {
        "report": report,
        "status": "completed" if completed else "interrupted",
    }


def _build_fallback_report(question_scores: list[dict]) -> ReportOutput:
    """LLM 失败时的本地兜底报告"""
    if not question_scores:
        return ReportOutput(
            total_score=0,
            grade="N/A",
            dimensions=DimensionScores(knowledge=0, depth=0, practice=0, expression=0),
            suggestions=["面试未能正常完成，建议重新开始。"],
            summary="面试中断，无法生成评估。",
        )

    n = len(question_scores)
    avg_total = round(sum(qs["total"] for qs in question_scores) / n, 1)
    avg_k = round(sum(qs["dimensions"]["knowledge"] for qs in question_scores) / n, 1)
    avg_d = round(sum(qs["dimensions"]["depth"] for qs in question_scores) / n, 1)
    avg_p = round(sum(qs["dimensions"]["practice"] for qs in question_scores) / n, 1)
    avg_e = round(sum(qs["dimensions"]["expression"] for qs in question_scores) / n, 1)

    if avg_total >= 8:
        grade = "优秀"
    elif avg_total >= 6:
        grade = "良好"
    elif avg_total >= 4:
        grade = "一般"
    else:
        grade = "待提升"

    return ReportOutput(
        total_score=avg_total,
        grade=grade,
        dimensions=DimensionScores(
            knowledge=int(avg_k), depth=int(avg_d), practice=int(avg_p), expression=int(avg_e)
        ),
        suggestions=[
            "建议复习核心基础知识，加深理解。",
            "多进行项目实战练习，积累实战经验。",
            "注意表达的逻辑性和条理性。",
        ],
        summary=f"完成 {n} 题，平均得分 {avg_total}/10，评级：{grade}。（本报告由系统自动生成）",
    )
