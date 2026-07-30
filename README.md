# 迅问 RapidFire Interview

> AI 技术面试官 — 模拟真实面试节奏，逐题深挖，即时反馈

## 关于本项目

**这是一个纯 Vibe Coding 项目**，全程由人类提出需求与反馈，AI 模型 **Qwen3.8 Max** 独立完成所有代码编写、架构设计与问题修复。项目中没有一行手写代码，供学习与参考。

开发工具：[QoderWork](https://qoder.com)（桌面端 AI Agent）

## 项目截图

### 开始页 — 选择岗位/难度，查看历史记录

![开始页](screenshots/start-page.png)

### 面试页 — 流式提问 + 实时进度面板

![面试页](screenshots/interview-page.png)

### 报告页 — 四维度评分 + 总评建议

![报告页](screenshots/report-page.png)

## 功能概览

- 选择岗位方向（AI Agent 开发 / Java 后端）与难度（初级/中级/高级）
- AI 面试官逐题提问，支持最多 2 轮追问
- 面试官提问带流式打字机效果（SSE）
- 提交回答后展示"面试官正在思考"状态
- 四维度评分：基础知识 / 原理深度 / 实战经验 / 表达逻辑
- 面试结束自动生成评估报告（总分 + 维度分 + 建议）
- 历史记录持久化，可随时回看报告

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | Vue 3 + Vite + vue-router |
| 后端 | Python 3.10 + FastAPI + Uvicorn |
| AI 编排 | LangGraph（状态机 + NodeInterrupt） |
| LLM | DeepSeek API（langchain-openai 兼容） |
| 存储 | SQLite（aiosqlite） |
| 流式通信 | Server-Sent Events (SSE) |

## 项目结构

```
RapidFire-Interview/
├── backend/                # FastAPI 后端
│   ├── app/
│   │   ├── api/            # 路由（sessions, answers, stream）
│   │   ├── graph/          # LangGraph 状态机（nodes, conditions, workflow）
│   │   ├── llm/            # LLM 客户端封装
│   │   ├── models/         # Pydantic schemas + DB
│   │   └── prompts/        # 提示词模板
│   ├── data/               # 题库 questions.json
│   └── tests/              # pytest 测试（9 cases）
├── frontend/               # Vue 3 前端
│   └── src/
│       ├── views/          # 三个页面（Start, Interview, Report）
│       ├── composables/    # useSSE 组合式函数
│       ├── api/            # 统一 API 层
│       └── styles/         # 全局样式（暗色主题）
├── prototype/              # HTML 静态原型（UI spec）
├── docs/                   # 需求文档 / 架构设计 / API 契约
├── screenshots/            # 项目截图
└── prompts.md              # 开发过程中使用的全部提示词
```

## 快速启动

### 后端

```bash
cd backend
pip install -e .
# 创建 .env 文件，填入你的 DeepSeek API Key：
# DEEPSEEK_API_KEY=sk-xxx
# DEEPSEEK_BASE_URL=https://api.deepseek.com
# DEEPSEEK_MODEL=deepseek-chat
python -m uvicorn app.main:app --host 0.0.0.0 --port 8081
```

### 前端

```bash
cd frontend
npm install
npm run dev
# 访问 http://localhost:5173
```

前端 Vite 已配置代理，`/api` 请求自动转发到后端 8081 端口。

## 提示词记录

本项目开发过程中使用的所有提示词已整理至 [prompts.md](prompts.md)，按开发阶段排列，包含需求定义、架构设计、前后端开发、Bug 修复等完整过程。可作为 Vibe Coding 实践的参考案例。

## License

MIT
