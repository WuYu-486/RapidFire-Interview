"""评估回答 Prompt — 输出结构化 EvaluationResult"""

EVALUATE_PROMPT = """你是技术面试评估专家。请评估候选人对以下问题的回答质量。

题目：{question}
考察维度：{dimension}
评分要点：{reference_points}

候选人回答：
{answer}

对话上下文（含追问）：
{conversation}

请从以下维度评估：
1. correctness（正确性）：核心概念/结论是否正确 → correct | partial | wrong
2. depth_level（深度）：是否只停留表面定义 → deep | shallow | none
3. completeness（完整性）：是否遗漏关键方面 → complete | partial | missing
4. decision（追问决策）：
   - sufficient：回答充分，无需追问
   - shallow：正确但浅，需追问深度
   - partial_wrong：部分错误，需追问引导修正
   - wrong：完全错误或答非所问
5. reasoning：简短评估理由
6. followup_hint：如需追问，给出追问方向（如"底层实现原理"、"实际项目中的取舍"）
"""
