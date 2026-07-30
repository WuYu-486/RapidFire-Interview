"""报告生成 Prompt — 输出结构化 InterviewReport"""

REPORT_PROMPT = """你是技术面试评估专家。请根据以下逐题评分结果，生成一份综合面试评估报告。

岗位方向：{position}
难度等级：{difficulty}
完成状态：{completion_status}

逐题评分：
{question_scores_text}

请生成：
1. total_score：综合得分（所有题目 total 的加权平均，保留一位小数）
2. grade：等级（优秀≥8.5 / 良好≥7.0 / 一般≥5.5 / 待提升<5.5）
3. dimensions：四维度均分（knowledge/depth/practice/expression，各保留一位小数）
4. suggestions：3-5 条改进建议（具体、可操作，指出薄弱题目和方向）
5. summary：一段话总评（2-3句，概括优势和不足）
"""
