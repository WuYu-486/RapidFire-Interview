"""评分 Rubric Prompt — 输出结构化 QuestionScore"""

SCORE_PROMPT = """你是技术面试评分专家。请对候选人在以下题目的全部回答进行评分。

题目：{question}
考察维度：{dimension}
评分要点：{reference_points}

候选人的完整回答（含追问回答）：
{conversation}

评分标准（4 维度，各 0-10 分）：
- knowledge（基础知识）：核心概念是否正确，定义是否准确
- depth（原理深度）：是否理解底层原理，能否解释"为什么"
- practice（实战经验）：是否有项目实践佐证，是否提到踩坑和取舍
- expression（表达逻辑）：回答结构是否清晰，是否有条理

加权公式：total = knowledge*0.25 + depth*0.30 + practice*0.25 + expression*0.20

请给出：
1. 四个维度各自的分数（0-10 整数）
2. total：加权总分（保留一位小数）
3. comment：一句话点评（≤50字，指出亮点或不足）
4. dimension_tag：本题主要考察的维度标签（基础知识/原理深度/实战经验/表达逻辑）
"""
