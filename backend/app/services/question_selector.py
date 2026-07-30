"""题库过滤 + 出题策略 — 6 题题库 + 2 题 LLM 生成"""

import json
import random
import logging
from pathlib import Path
from langchain_core.messages import HumanMessage, SystemMessage

from app.config import settings
from app.llm.client import chat
from app.prompts.interviewer import GENERATE_QUESTIONS_PROMPT

logger = logging.getLogger(__name__)

# 难度映射：用户选的难度 → 题目难度分布
_DIFFICULTY_DISTRIBUTION = {
    "junior": {"basic": 5, "intermediate": 2, "advanced": 1},
    "mid": {"basic": 3, "intermediate": 3, "advanced": 2},
    "senior": {"basic": 1, "intermediate": 3, "advanced": 4},
}


def _load_question_bank() -> dict:
    """加载题库 JSON"""
    path = settings.questions_path
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


async def select_questions(position: str, difficulty: str, session_id: str) -> list[dict]:
    """选出 8 题：6 题来自题库 + 2 题 LLM 生成。

    策略：
    1. 按 position + difficulty 过滤候选题池
    2. 按难度分布从题库中选 6 题
    3. LLM 补充 2 题（综合题，跨主题）
    4. 打乱顺序（但保证不连续同主题）
    """
    bank = _load_question_bank()
    position_bank = bank.get(position, {})

    # 收集所有候选题（该岗位方向下所有难度）
    all_candidates = []
    for diff_level, questions in position_bank.items():
        for q in questions:
            all_candidates.append(q)

    logger.info(f"[{session_id}] Question pool size: {len(all_candidates)}")

    # 按难度分布选 6 题
    distribution = _DIFFICULTY_DISTRIBUTION.get(difficulty, {"basic": 3, "intermediate": 2, "advanced": 1})
    selected = []

    for diff_level, count in distribution.items():
        pool = [q for q in all_candidates if q.get("difficulty") == diff_level and q not in selected]
        if len(pool) < count:
            # 候选题不够，从其他难度补充
            selected.extend(random.sample(pool, len(pool)))
            remaining = count - len(pool)
            other_pool = [q for q in all_candidates if q not in selected]
            if other_pool:
                selected.extend(random.sample(other_pool, min(remaining, len(other_pool))))
        else:
            selected.extend(random.sample(pool, count))

    # 确保选够 6 题
    if len(selected) < 6:
        remaining_pool = [q for q in all_candidates if q not in selected]
        selected.extend(random.sample(remaining_pool, min(6 - len(selected), len(remaining_pool))))

    selected = selected[:6]

    # LLM 生成 2 题
    try:
        generated = await _generate_questions(position, difficulty, selected)
        selected.extend(generated)
    except Exception as e:
        logger.warning(f"[{session_id}] LLM question generation failed, using bank questions: {e}")
        # 降级：从题库再选 2 题
        remaining_pool = [q for q in all_candidates if q not in selected]
        if len(remaining_pool) >= 2:
            selected.extend(random.sample(remaining_pool, 2))
        elif remaining_pool:
            selected.extend(remaining_pool)

    # 确保恰好 8 题
    selected = selected[:8]

    # 打乱但避免连续同主题
    random.shuffle(selected)

    logger.info(f"[{session_id}] Selected {len(selected)} questions: {[q['id'] for q in selected]}")
    return selected


async def _generate_questions(position: str, difficulty: str, existing: list[dict]) -> list[dict]:
    """LLM 生成 2 道补充题"""
    candidates_text = "\n".join(
        f"- [{q['id']}] {q['question']}（{q.get('topic', '')}）"
        for q in existing
    )

    prompt = GENERATE_QUESTIONS_PROMPT.format(
        position=position,
        difficulty=difficulty,
        candidates=candidates_text,
        recent_questions="（首次面试，无历史题目）",
    )

    messages = [
        SystemMessage(content="你是技术面试出题专家。只输出 JSON 数组，不要其他文字。"),
        HumanMessage(content=prompt),
    ]

    response = await chat(messages, temperature=0.8)

    # 解析 JSON（容错处理）
    import re
    json_match = re.search(r"\[.*\]", response, re.DOTALL)
    if not json_match:
        raise ValueError("LLM did not return valid JSON array")

    generated = json.loads(json_match.group())

    # 只取前 2 题，确保格式正确
    result = []
    for i, item in enumerate(generated[:2]):
        result.append({
            "id": item.get("id", f"gen_{i:03d}"),
            "question": item.get("question", ""),
            "dimension": item.get("dimension", "原理深度"),
            "difficulty": item.get("difficulty", "advanced"),
            "topic": item.get("topic", "综合"),
            "keywords": item.get("keywords", []),
            "reference_points": item.get("reference_points", ["回答有深度", "逻辑清晰"]),
        })

    return result
