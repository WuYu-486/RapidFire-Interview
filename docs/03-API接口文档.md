# 迅问（RapidFire Interview）— API 接口文档

> 版本：v0.1 | 日期：2026-07-29 | 状态：契约定义（前后端严格遵守）

## 通用约定

### Base URL

```
http://localhost:8000/api
```

### 统一响应结构

所有 REST 接口（SSE 除外）返回以下 JSON 结构：

```json
{
  "code": 0,
  "message": "success",
  "data": { }
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| code | int | 0 = 成功，非 0 = 错误（见错误码表） |
| message | string | 人类可读描述 |
| data | object / null | 业务数据，错误时为 null |

### 错误码表

| code | 含义 | 触发场景 |
|------|------|----------|
| 0 | 成功 | — |
| 1001 | 参数校验失败 | position/difficulty 不合法、answer 为空 |
| 1002 | 会话不存在 | session_id 无效 |
| 1003 | 会话状态冲突 | 对已完成的会话提交回答 |
| 1004 | 非等待回答状态 | 当前不在 interrupt 点，无法接收 answer |
| 1005 | 报告未生成 | 面试尚未结束或报告生成中 |
| 2001 | LLM 服务异常 | DeepSeek API 超时 / 返回错误 |
| 2002 | 评分解析失败 | LLM 输出不符合结构化 schema（已重试） |
| 5000 | 服务器内部错误 | 未预期异常 |

### 通用枚举值

```
position:   "ai_agent" | "java_backend"
difficulty: "junior" | "mid" | "senior"
status:     "running" | "completed" | "interrupted"
phase:      "awaiting_answer" | "processing" | "finished"
```

---

## 一、创建面试会话

### POST /api/sessions

创建新面试会话。后端触发 `init_session`（生成 8 题序列）+ `present_question`（出第 1 题），然后进入 interrupt 等待用户回答。

**请求体：**

```json
{
  "position": "ai_agent",
  "difficulty": "mid"
}
```

**响应 200：**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "session_id": "interview_a3f8b2c1d4e5",
    "position": "ai_agent",
    "difficulty": "mid",
    "status": "running",
    "total_questions": 8,
    "created_at": "2026-07-29T14:30:00+08:00"
  }
}
```

**错误响应（参数不合法）：**

```json
{
  "code": 1001,
  "message": "difficulty must be one of: junior, mid, senior",
  "data": null
}
```

---

## 二、获取会话状态

### GET /api/sessions/{session_id}/state

获取面试当前进度。前端用于：页面加载时恢复状态、断线重连后同步进度。

**路径参数：** session_id

**响应 200：**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "session_id": "interview_a3f8b2c1d4e5",
    "position": "ai_agent",
    "difficulty": "mid",
    "status": "running",
    "phase": "awaiting_answer",
    "current_index": 2,
    "total_questions": 8,
    "current_question": {
      "index": 2,
      "question_id": "ag_m_003",
      "text": "Function Calling 和 ReAct 模式有什么本质区别？在什么场景下你会选择 ReAct 而不是直接用 Function Calling？",
      "dimension": "原理深度"
    },
    "followup_count": 0,
    "completed_questions": [
      {
        "index": 0,
        "question_id": "ag_m_001",
        "text": "请解释 RAG 的核心架构，以及 Embedding 模型在其中扮演的角色。",
        "score": 8,
        "followup_used": 1
      },
      {
        "index": 1,
        "question_id": "ag_m_002",
        "text": "线上 RAG 系统召回效果突然变差了，你的排查思路是什么？",
        "score": 9,
        "followup_used": 0
      }
    ],
    "stats": {
      "average_score": 8.5,
      "total_followups": 1,
      "elapsed_seconds": 1052,
      "estimated_remaining_minutes": 28
    },
    "created_at": "2026-07-29T14:30:00+08:00"
  }
}
```

**字段说明（对应原型页面数据点）：**

| 字段 | 对应 UI 位置 |
|------|-------------|
| current_index / total_questions | 进度环 "3/8"、顶栏元信息 |
| current_question.text | 聊天区当前面试官消息 |
| followup_count | 侧边栏"追问层级：0 / 2" |
| completed_questions[].score | 题目进度列表右侧分数 |
| stats.average_score | 侧边栏"当前均分" |
| stats.total_followups | 侧边栏"追问次数" |
| stats.elapsed_seconds | 侧边栏计时器 |
| stats.estimated_remaining_minutes | 侧边栏"预计剩余" |
| phase | 前端判断是否显示输入框 |

---

## 三、提交用户回答

### POST /api/sessions/{session_id}/answer

提交当前题目的用户回答。后端触发 LangGraph `resume` → `evaluate_answer` → 条件路由（追问 or 评分）。

**路径参数：** session_id

**请求体：**

```json
{
  "answer": "Function Calling 是模型在单轮对话中调用外部工具的机制，由模型决定调用哪个函数及参数。ReAct 是多轮循环：Reasoning → Action → Observation → 再 Reasoning，直到得出最终答案。选 ReAct 的场景是需要多步推理、中间结果影响下一步决策的复杂任务。"
}
```

**响应 200（回答已接收，后续通过 SSE 推送）：**

```json
{
  "code": 0,
  "message": "answer received",
  "data": {
    "received_at": "2026-07-29T14:47:32+08:00",
    "question_index": 2,
    "followup_round": 0
  }
}
```

**错误响应（非等待状态）：**

```json
{
  "code": 1004,
  "message": "session is not awaiting answer, current phase: processing",
  "data": null
}
```

**说明：** 提交回答后，面试官的后续消息（追问 / 评分 / 下一题）通过 SSE 流式推送。前端应在提交回答后立即建立/复用 SSE 连接等待事件。

---

## 四、SSE 流式接口

### GET /api/sessions/{session_id}/stream

Server-Sent Events 端点。前端通过 `EventSource` 或 `fetch` + `ReadableStream` 消费。

**路径参数：** session_id

**查询参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| last_event_id | string | 否 | 断线重连时传入最后收到的事件 ID，服务端从该点续推 |

**响应头：**

```
Content-Type: text/event-stream
Cache-Control: no-cache
Connection: keep-alive
X-Accel-Buffering: no
```

### 事件类型定义

#### event: `question`

面试官出题 / 追问的流式 token。前端逐 token 拼接渲染打字机效果。

```
id: evt_001
event: question
data: {"type":"token","content":"请","msg_id":"msg_q3_01"}

id: evt_002
event: question
data: {"type":"token","content":"解释","msg_id":"msg_q3_01"}

id: evt_003
event: question
data: {"type":"token","content":"RAG","msg_id":"msg_q3_01"}

id: evt_004
event: question
data: {"type":"done","msg_id":"msg_q3_01","message_type":"question","question_index":0,"followup_round":0}
```

**data 字段说明：**

| 字段 | 类型 | 说明 |
|------|------|------|
| type | string | `"token"` = 流式片段，`"done"` = 本条消息结束 |
| content | string | token 文本（type=token 时） |
| msg_id | string | 消息唯一 ID，同一消息的所有 token 共享 |
| message_type | string | `"question"` / `"followup"`（type=done 时） |
| question_index | int | 第几题（0-based，type=done 时） |
| followup_round | int | 0=首次出题，1/2=第 N 次追问（type=done 时） |

#### event: `score`

本题评分完成。完整 JSON 一次性推送（非流式）。

```
id: evt_010
event: score
data: {"question_index":0,"question_id":"ag_m_001","dimensions":{"knowledge":8,"depth":8,"practice":9,"expression":8},"total":8.2,"comment":"回答覆盖了核心架构，追问部分有实战经验。可补充 reranker。","followup_used":1}
```

**data 字段说明：**

| 字段 | 类型 | 说明 |
|------|------|------|
| question_index | int | 第几题 |
| question_id | string | 题目 ID |
| dimensions | object | 四维度分（knowledge/depth/practice/expression，各 0-10） |
| total | float | 加权总分 |
| comment | string | 一句话点评 |
| followup_used | int | 本题追问次数 |

#### event: `question_change`

题目切换信号。前端收到后更新进度面板（题号、进度环、题目列表状态）。

```
id: evt_011
event: question_change
data: {"from_index":0,"to_index":1,"completed":1,"total":8,"stats":{"average_score":8.2,"total_followups":1,"elapsed_seconds":480,"estimated_remaining_minutes":32}}
```

#### event: `report`

面试结束，报告生成完毕。完整 JSON 一次性推送。

```
id: evt_020
event: report
data: {"session_id":"interview_a3f8b2c1d4e5","total_score":7.8,"dimensions":{"knowledge":8.5,"depth":7.2,"practice":7.6,"expression":8.0},"grade":"良好","completed":true,"questions_answered":8,"total_questions":8,"duration_seconds":2280,"suggestions":["深化原理层理解。建议阅读 ReAct 原论文和 MemGPT 论文。","补充实战案例。整理 2-3 个项目中的典型问题及解决方案。","练习结构化表达。用结论先行+分点展开的框架组织答案。"],"summary":"具备中级水平，基础知识扎实，原理深度和实战经验有提升空间。","question_scores":[{"question_index":0,"question_id":"ag_m_001","text":"请解释 RAG 的核心架构...","total":8.2,"comment":"...","followup_used":1,"dimension_tag":"基础知识"},{"question_index":1,"question_id":"ag_m_002","text":"线上 RAG 系统召回效果突然变差...","total":9.0,"comment":"...","followup_used":0,"dimension_tag":"实战经验"}]}
```

**data 字段说明（对应报告页数据点）：**

| 字段 | 对应 UI 位置 |
|------|-------------|
| total_score | 报告页大数字 "7.8 / 10" |
| grade | 等级标签 "良好 — 具备中级水平" |
| dimensions | 四维度进度条 + 分数 |
| completed / questions_answered | 头部 "8/8 题完成" |
| duration_seconds | 头部 "用时 38 分钟" |
| suggestions[] | 改进建议列表（3 条） |
| summary | 总评段落 |
| question_scores[] | 逐题点评卡片 |
| question_scores[].dimension_tag | 卡片底部标签 |
| question_scores[].followup_used | "追问 N 次" 标签 |

#### event: `error`

服务端错误通知。

```
id: evt_099
event: error
data: {"code":2001,"message":"LLM service timeout, please retry"}
```

#### event: `heartbeat`

保活心跳（每 15 秒），前端无需处理，用于防止代理/网关断开空闲连接。

```
id: evt_hb
event: heartbeat
data: {"ts":1753776452}
```

### SSE 连接生命周期

```
前端建立连接 ──→ 收到 question tokens ──→ 收到 done ──→ 用户输入回答
                                                           │
                                                    POST /answer
                                                           │
                                              ┌────────────┴────────────┐
                                              │                         │
                                        收到 question              收到 score
                                        (追问 tokens)          (本题评分)
                                              │                         │
                                        用户再次回答              收到 question_change
                                              │                  (下一题信号)
                                              ...                       │
                                                              收到 question tokens
                                                              (下一题出题)
                                              ...
                                                        收到 report（面试结束）
                                                                │
                                                          前端关闭连接
```

---

## 五、结束面试

### POST /api/sessions/{session_id}/end

用户主动结束面试。后端对已答题目生成部分报告，状态变为 `interrupted`。

**路径参数：** session_id

**请求体：** 无（或空 JSON `{}`）

**响应 200：**

```json
{
  "code": 0,
  "message": "session ended",
  "data": {
    "session_id": "interview_a3f8b2c1d4e5",
    "status": "interrupted",
    "questions_answered": 5,
    "total_questions": 8,
    "report_available": true
  }
}
```

**错误响应（已完成）：**

```json
{
  "code": 1003,
  "message": "session already completed",
  "data": null
}
```

---

## 六、获取面试报告

### GET /api/sessions/{session_id}/report

获取完整评估报告。面试结束（completed / interrupted）后可调用。

**路径参数：** session_id

**响应 200：**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "session_id": "interview_a3f8b2c1d4e5",
    "position": "ai_agent",
    "difficulty": "mid",
    "status": "completed",
    "total_score": 7.8,
    "grade": "良好",
    "dimensions": {
      "knowledge": 8.5,
      "depth": 7.2,
      "practice": 7.6,
      "expression": 8.0
    },
    "completed": true,
    "questions_answered": 8,
    "total_questions": 8,
    "duration_seconds": 2280,
    "created_at": "2026-07-29T14:30:00+08:00",
    "finished_at": "2026-07-29T15:08:00+08:00",
    "question_scores": [
      {
        "question_index": 0,
        "question_id": "ag_m_001",
        "text": "请解释 RAG 的核心架构，以及 Embedding 模型在其中扮演的角色",
        "dimensions": { "knowledge": 8, "depth": 8, "practice": 9, "expression": 8 },
        "total": 8.2,
        "comment": "核心概念阐述准确，追问回答中提到了阈值兜底和 query rewriting。扣分点：未提及 reranker。",
        "followup_used": 1,
        "dimension_tag": "基础知识"
      },
      {
        "question_index": 1,
        "question_id": "ag_m_002",
        "text": "线上 RAG 系统召回效果突然变差，你的排查思路是什么？",
        "dimensions": { "knowledge": 9, "depth": 9, "practice": 9, "expression": 9 },
        "total": 9.0,
        "comment": "排查方法论成熟，分环节定位正确。回答充分无需追问。",
        "followup_used": 0,
        "dimension_tag": "实战经验"
      }
    ],
    "suggestions": [
      "深化原理层理解。在 ReAct 循环机制和 Agent 记忆系统两题上，回答停留在"是什么"层面。建议阅读 ReAct 原论文和 MemGPT 论文。",
      "补充实战案例。多 Agent 协作和记忆系统两题缺乏项目实证。建议整理 2-3 个典型问题及解决方案。",
      "练习结构化表达。部分回答信息点散落，建议用"结论先行 + 分点展开"的结构组织答案。"
    ],
    "summary": "具备中级水平。基础知识扎实（8.5），表达清晰有条理（8.0）。原理深度（7.2）和实战经验（7.6）是主要提升方向。"
  }
}
```

**错误响应（报告未生成）：**

```json
{
  "code": 1005,
  "message": "report not available, session still running",
  "data": null
}
```

---

## 七、获取历史会话列表

### GET /api/sessions

获取所有历史面试记录。对应开始页左侧"面试记录"面板。

**查询参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| limit | int | 否 | 返回条数，默认 20 |
| offset | int | 否 | 偏移量，默认 0 |

**响应 200：**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "total": 3,
    "sessions": [
      {
        "session_id": "interview_a3f8b2c1d4e5",
        "position": "ai_agent",
        "difficulty": "mid",
        "status": "completed",
        "total_score": 7.8,
        "questions_answered": 8,
        "total_questions": 8,
        "duration_seconds": 2280,
        "created_at": "2026-07-29T14:30:00+08:00"
      },
      {
        "session_id": "interview_b7c2d1e8f9a0",
        "position": "ai_agent",
        "difficulty": "junior",
        "status": "completed",
        "total_score": 8.4,
        "questions_answered": 8,
        "total_questions": 8,
        "duration_seconds": 1860,
        "created_at": "2026-07-26T10:15:00+08:00"
      },
      {
        "session_id": "interview_c4d5e6f7a8b9",
        "position": "java_backend",
        "difficulty": "mid",
        "status": "interrupted",
        "total_score": 6.9,
        "questions_answered": 6,
        "total_questions": 8,
        "duration_seconds": 1440,
        "created_at": "2026-07-22T16:00:00+08:00"
      }
    ]
  }
}
```

**字段说明（对应开始页历史记录卡片）：**

| 字段 | 对应 UI 位置 |
|------|-------------|
| position + difficulty | 卡片标题 "AI Agent 开发 · 中级" |
| total_score | 卡片右侧大分数 "7.8" |
| created_at | 卡片日期 "2026-07-29" |
| questions_answered / total_questions | "8/8 题" |
| duration_seconds | "38 分钟" / "中断" |
| status | 中断标记 |

---

## 八、获取会话对话记录

### GET /api/sessions/{session_id}/messages

获取已完成/中断会话的完整对话记录。对应报告页"回顾面试过程"功能。

**路径参数：** session_id

**响应 200：**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "session_id": "interview_a3f8b2c1d4e5",
    "messages": [
      {
        "msg_id": "msg_q1_01",
        "role": "interviewer",
        "message_type": "question",
        "question_index": 0,
        "followup_round": 0,
        "content": "请解释 RAG（检索增强生成）的核心架构，以及 Embedding 模型在其中扮演的角色。为什么不能直接把所有文档塞进 Prompt？",
        "created_at": "2026-07-29T14:30:05+08:00"
      },
      {
        "msg_id": "msg_a1_01",
        "role": "user",
        "message_type": "answer",
        "question_index": 0,
        "followup_round": 0,
        "content": "RAG 的核心是先检索再生成...",
        "created_at": "2026-07-29T14:32:18+08:00"
      },
      {
        "msg_id": "msg_q1_02",
        "role": "interviewer",
        "message_type": "followup",
        "question_index": 0,
        "followup_round": 1,
        "content": "你提到"语义相近的内容距离也近"，那在实际项目中，你是怎么评估和选择 Embedding 模型的？",
        "created_at": "2026-07-29T14:32:25+08:00"
      },
      {
        "msg_id": "msg_a1_02",
        "role": "user",
        "message_type": "answer",
        "question_index": 0,
        "followup_round": 1,
        "content": "选 Embedding 模型一般看 MTEB 排行榜...",
        "created_at": "2026-07-29T14:35:02+08:00"
      },
      {
        "msg_id": "msg_s1",
        "role": "system",
        "message_type": "score",
        "question_index": 0,
        "followup_round": null,
        "content": "回答覆盖了核心架构和 Embedding 的作用...",
        "score": {
          "total": 8.2,
          "dimensions": { "knowledge": 8, "depth": 8, "practice": 9, "expression": 8 },
          "comment": "可补充 reranker 的作用"
        },
        "created_at": "2026-07-29T14:35:10+08:00"
      }
    ]
  }
}
```

---

## 九、前端页面 — 接口映射表

### 开始面试页（StartView）

| UI 数据点 | 接口 | 字段路径 |
|-----------|------|----------|
| 岗位方向选择卡片 | POST /sessions | 请求体 position |
| 难度选择按钮 | POST /sessions | 请求体 difficulty |
| "开始面试"按钮 | POST /sessions | 触发创建，响应返回 session_id |
| 历史记录列表（标题/分数/日期/题数/时长） | GET /sessions | data.sessions[] |
| 点击历史 → 维度分预览 | GET /sessions/{id}/report | data.dimensions |
| 点击历史 → "查看完整报告"链接 | 路由跳转 ReportView | 携带 session_id |

### 面试进行页（InterviewView）

| UI 数据点 | 接口 | 字段路径 |
|-----------|------|----------|
| 顶栏 "AI Agent 开发 · 中级" | GET /sessions/{id}/state | data.position + data.difficulty |
| 面试官出题（打字机效果） | SSE event: question | data.content（逐 token） |
| 追问消息（打字机效果） | SSE event: question | data.message_type = "followup" |
| 用户输入框 + 发送 | POST /sessions/{id}/answer | 请求体 answer |
| 本题评分气泡 | SSE event: score | data.total + data.comment |
| 进度环 "3/8" | SSE event: question_change | data.to_index + data.total |
| 侧边栏"当前第 N 题" | GET /state 或 SSE question_change | data.current_index |
| 侧边栏"追问层级 0/2" | GET /state | data.followup_count |
| 侧边栏"已完成 N 题" | SSE question_change | data.completed |
| 侧边栏"当前均分" | SSE question_change | data.stats.average_score |
| 侧边栏"追问次数" | SSE question_change | data.stats.total_followups |
| 侧边栏计时器 | 前端本地计时 + GET /state | data.stats.elapsed_seconds（恢复时） |
| 侧边栏"预计剩余" | SSE question_change | data.stats.estimated_remaining_minutes |
| 题目进度列表（8 题状态 + 分数） | GET /state | data.completed_questions[] |
| "结束面试"按钮 | POST /sessions/{id}/end | 响应确认 |
| 面试结束 → 跳转报告页 | SSE event: report | 收到后路由跳转 |

### 面试报告页（ReportView）

| UI 数据点 | 接口 | 字段路径 |
|-----------|------|----------|
| 头部 "AI Agent 开发 · 中级 · 日期 · 用时 · 8/8" | GET /report | position, difficulty, created_at, duration_seconds, questions_answered |
| 总分大数字 "7.8 / 10" | GET /report | data.total_score |
| 等级标签 "良好" | GET /report | data.grade |
| 四维度进度条 + 分数 | GET /report | data.dimensions |
| 逐题卡片：题目文本 | GET /report | data.question_scores[].text |
| 逐题卡片：分数徽章 | GET /report | data.question_scores[].total |
| 逐题卡片：点评文字 | GET /report | data.question_scores[].comment |
| 逐题卡片："追问 N 次"标签 | GET /report | data.question_scores[].followup_used |
| 逐题卡片：维度标签 | GET /report | data.question_scores[].dimension_tag |
| 改进建议（3 条） | GET /report | data.suggestions[] |
| "再来一次"按钮 | 路由跳转 StartView | — |
| "回顾面试过程"按钮 | GET /sessions/{id}/messages | 完整对话记录 |

---

## 十、接口调用时序（完整面试流程）

```
前端                                    后端
 │                                       │
 │  POST /api/sessions                   │
 │  {position, difficulty}               │
 │ ─────────────────────────────────────> │  init_session + present_question
 │  200 {session_id}                     │
 │ <───────────────────────────────────── │
 │                                       │
 │  GET /api/sessions/{id}/stream        │
 │ ─────────────────────────────────────> │  SSE 连接建立
 │  event: question (tokens...)          │
 │ <─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ │  第 1 题流式推送
 │  event: question (done)               │
 │ <───────────────────────────────────── │
 │                                       │
 │  [用户输入回答]                         │
 │  POST /api/sessions/{id}/answer       │
 │  {answer: "..."}                      │
 │ ─────────────────────────────────────> │  resume → evaluate
 │  200 {received}                       │
 │ <───────────────────────────────────── │
 │                                       │
 │  event: question (tokens...)          │  [若追问]
 │ <─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ │  追问流式推送
 │  event: question (done, followup)     │
 │ <───────────────────────────────────── │
 │                                       │
 │  POST /api/sessions/{id}/answer       │  用户补充回答
 │ ─────────────────────────────────────> │
 │                                       │
 │  event: score                         │  本题评分
 │ <───────────────────────────────────── │
 │  event: question_change               │  进度更新
 │ <───────────────────────────────────── │
 │  event: question (tokens...)          │  第 2 题出题
 │ <─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ │
 │                                       │
 │  ... 重复 8 题 ...                     │
 │                                       │
 │  event: report                        │  面试结束
 │ <───────────────────────────────────── │
 │                                       │
 │  [前端关闭 SSE，跳转报告页]             │
 │  GET /api/sessions/{id}/report        │
 │ ─────────────────────────────────────> │
 │  200 {完整报告 JSON}                   │
 │ <───────────────────────────────────── │
```
