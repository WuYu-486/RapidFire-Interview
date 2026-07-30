<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { createSession, listSessions, getReport } from '../api'

const router = useRouter()

const position = ref('ai_agent')
const difficulty = ref('mid')
const loading = ref(false)
const errorMsg = ref('')

const historyLoading = ref(true)
const sessions = ref([])
const preview = ref(null)
const previewLoading = ref(false)
const activeSession = ref(null)

const positions = [
  { key: 'ai_agent', icon: '🤖', name: 'AI Agent 开发', desc: 'LLM / RAG / 工具链' },
  { key: 'java_backend', icon: '☕', name: 'Java 后端开发', desc: 'Spring / 并发 / 分布式' },
]

const difficulties = [
  { key: 'junior', label: '初级' },
  { key: 'mid', label: '中级' },
  { key: 'senior', label: '高级' },
]

const posLabel = (p) => p === 'ai_agent' ? 'AI Agent 开发' : 'Java 后端'
const diffLabel = (d) => ({ junior: '初级', mid: '中级', senior: '高级' }[d] || d)

function formatDuration(sec) {
  if (!sec) return '—'
  return Math.round(sec / 60) + ' 分钟'
}

function formatDate(iso) {
  if (!iso) return ''
  return iso.slice(0, 10)
}

async function loadHistory() {
  historyLoading.value = true
  try {
    const data = await listSessions()
    sessions.value = data.sessions || []
  } catch (e) {
    sessions.value = []
  } finally {
    historyLoading.value = false
  }
}

async function showPreview(session) {
  activeSession.value = session.session_id
  previewLoading.value = true
  preview.value = null
  try {
    const report = await getReport(session.session_id)
    preview.value = report
  } catch (e) {
    preview.value = null
  } finally {
    previewLoading.value = false
  }
}

function goToReport(sessionId) {
  router.push(`/report/${sessionId}`)
}

async function startInterview() {
  loading.value = true
  errorMsg.value = ''
  try {
    const data = await createSession(position.value, difficulty.value)
    router.push(`/interview/${data.session_id}`)
  } catch (e) {
    errorMsg.value = e.message || '创建面试失败'
  } finally {
    loading.value = false
  }
}

onMounted(loadHistory)
</script>

<template>
  <div class="page">
    <div class="container">
      <div class="logo">
        <h1>迅问<span>.</span></h1>
        <p>AI 技术面试官 — 模拟真实面试节奏，逐题深挖，即时反馈</p>
      </div>

      <div class="layout">
        <!-- Left: History -->
        <div class="history-panel">
          <h2>面试记录</h2>

          <div v-if="historyLoading" class="history-empty">加载中...</div>

          <div v-else-if="sessions.length === 0" class="history-empty">
            暂无面试记录，开始你的第一场面试吧
          </div>

          <div v-else class="history-list">
            <div
              v-for="s in sessions"
              :key="s.session_id"
              class="history-item"
              :class="{ active: activeSession === s.session_id }"
              @click="showPreview(s)"
            >
              <div class="h-top">
                <span class="h-title">{{ posLabel(s.position) }} · {{ diffLabel(s.difficulty) }}</span>
                <span class="h-score">{{ s.total_score != null ? s.total_score : '—' }}</span>
              </div>
              <div class="h-meta">
                <span>{{ formatDate(s.created_at) }}</span>
                <span>{{ s.questions_answered }}/{{ s.total_questions }} 题</span>
                <span>{{ s.status === 'interrupted' ? '中断' : formatDuration(s.duration_seconds) }}</span>
              </div>
            </div>
          </div>

          <!-- Report preview -->
          <div v-if="previewLoading" class="report-preview show">
            <p style="color: var(--text-muted); font-size: 13px;">加载报告摘要...</p>
          </div>
          <div v-else-if="preview" class="report-preview show">
            <h3>{{ posLabel(preview.position) }} · {{ diffLabel(preview.difficulty) }} · {{ preview.total_score }} 分</h3>
            <div class="preview-scores">
              <div class="preview-score-item"><span>基础知识</span><span class="val">{{ preview.dimensions.knowledge }}</span></div>
              <div class="preview-score-item"><span>原理深度</span><span class="val">{{ preview.dimensions.depth }}</span></div>
              <div class="preview-score-item"><span>实战经验</span><span class="val">{{ preview.dimensions.practice }}</span></div>
              <div class="preview-score-item"><span>表达逻辑</span><span class="val">{{ preview.dimensions.expression }}</span></div>
            </div>
            <a class="preview-link" @click.prevent="goToReport(preview.session_id)">查看完整报告 →</a>
          </div>
        </div>

        <!-- Right: Config -->
        <div class="config-panel">
          <div class="section-label">岗位方向</div>
          <div class="position-grid">
            <div
              v-for="p in positions"
              :key="p.key"
              class="position-card"
              :class="{ selected: position === p.key }"
              @click="position = p.key"
            >
              <div class="icon">{{ p.icon }}</div>
              <div class="name">{{ p.name }}</div>
              <div class="desc">{{ p.desc }}</div>
            </div>
          </div>

          <div class="section-label">难度等级</div>
          <div class="difficulty-row">
            <button
              v-for="d in difficulties"
              :key="d.key"
              class="diff-btn"
              :class="{ selected: difficulty === d.key }"
              @click="difficulty = d.key"
            >{{ d.label }}</button>
          </div>

          <button class="start-btn" :disabled="loading" @click="startInterview">
            {{ loading ? '正在创建...' : '开始面试' }}
          </button>

          <p v-if="errorMsg" class="error-msg">{{ errorMsg }}</p>

          <div class="info-bar">
            <span class="info-item"><strong>8</strong> 道题目</span>
            <span class="info-item">每题追问 <strong>≤ 2</strong> 次</span>
            <span class="info-item">预计 <strong>30-45</strong> 分钟</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px 20px;
}

.container { width: 100%; max-width: 900px; }

.logo { text-align: center; margin-bottom: 40px; }
.logo h1 { font-size: 32px; font-weight: 700; letter-spacing: 2px; margin-bottom: 8px; }
.logo h1 span { color: var(--accent); }
.logo p { color: var(--text-secondary); font-size: 15px; }

.layout {
  display: grid;
  grid-template-columns: 320px 1fr;
  gap: 20px;
  align-items: start;
}

.history-panel {
  background: var(--bg-surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 24px;
}

.history-panel h2 {
  font-size: 14px; font-weight: 600; color: var(--text-secondary);
  margin-bottom: 18px; display: flex; align-items: center; gap: 8px;
}
.history-panel h2::before {
  content: ""; display: inline-block; width: 3px; height: 14px;
  background: var(--accent); border-radius: 2px;
}

.history-list { display: flex; flex-direction: column; gap: 10px; }

.history-item {
  background: var(--bg-elevated); border: 1px solid var(--border);
  border-radius: 10px; padding: 16px; cursor: pointer; transition: all 0.2s ease;
}
.history-item:hover { border-color: var(--border-hover); transform: translateY(-1px); }
.history-item.active { border-color: var(--accent); background: var(--accent-glow); }

.h-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.h-title { font-size: 13px; font-weight: 600; }
.h-score { font-size: 16px; font-weight: 800; color: var(--accent); }
.h-meta { font-size: 12px; color: var(--text-muted); display: flex; gap: 12px; }

.history-empty { text-align: center; padding: 32px 16px; color: var(--text-muted); font-size: 13px; }

.config-panel {
  background: var(--bg-surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 36px;
}

.section-label {
  font-size: 13px; font-weight: 600; color: var(--text-secondary);
  text-transform: uppercase; letter-spacing: 1px; margin-bottom: 14px;
}

.position-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 32px; }

.position-card {
  background: var(--bg-elevated); border: 1.5px solid var(--border); border-radius: 10px;
  padding: 20px 16px; cursor: pointer; transition: all 0.2s ease; text-align: center;
}
.position-card:hover { border-color: var(--border-hover); transform: translateY(-1px); }
.position-card.selected { border-color: var(--accent); background: var(--accent-glow); box-shadow: 0 0 20px rgba(79, 140, 255, 0.08); }
.position-card .icon { font-size: 28px; margin-bottom: 10px; }
.position-card .name { font-size: 14px; font-weight: 600; margin-bottom: 4px; }
.position-card .desc { font-size: 12px; color: var(--text-muted); }

.difficulty-row { display: flex; gap: 10px; margin-bottom: 36px; }
.diff-btn {
  flex: 1; padding: 12px 0; border: 1.5px solid var(--border); border-radius: 8px;
  background: var(--bg-elevated); color: var(--text-secondary); font-size: 14px;
  font-weight: 500; cursor: pointer; transition: all 0.2s ease;
}
.diff-btn:hover { border-color: var(--border-hover); color: var(--text-primary); }
.diff-btn.selected { border-color: var(--accent); color: var(--accent); background: var(--accent-glow); }

.start-btn {
  width: 100%; padding: 16px; border: none; border-radius: 10px;
  background: var(--accent); color: #fff; font-size: 16px; font-weight: 600;
  cursor: pointer; transition: all 0.2s ease; letter-spacing: 1px;
}
.start-btn:hover:not(:disabled) { background: var(--accent-hover); box-shadow: 0 4px 24px rgba(79, 140, 255, 0.3); transform: translateY(-1px); }
.start-btn:active:not(:disabled) { transform: translateY(0); }
.start-btn:disabled { opacity: 0.6; cursor: not-allowed; }

.error-msg { color: var(--danger); font-size: 13px; margin-top: 12px; text-align: center; }

.info-bar {
  display: flex; justify-content: center; gap: 24px;
  margin-top: 24px; padding-top: 20px; border-top: 1px solid var(--border);
}
.info-item { font-size: 13px; color: var(--text-muted); }
.info-item strong { color: var(--text-secondary); font-weight: 600; }

.report-preview {
  margin-top: 16px; background: var(--bg-elevated); border: 1px solid var(--border);
  border-radius: 10px; padding: 20px; animation: fadeIn 0.3s ease;
}
.report-preview.show { display: block; }
.report-preview h3 { font-size: 14px; font-weight: 600; margin-bottom: 14px; }

.preview-scores { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 14px; }
.preview-score-item {
  display: flex; justify-content: space-between; font-size: 12px; color: var(--text-secondary);
  padding: 6px 10px; background: var(--bg-surface); border-radius: 6px;
}
.preview-score-item .val { font-weight: 700; color: var(--accent); }

.preview-link {
  display: inline-block; font-size: 13px; color: var(--accent);
  text-decoration: none; font-weight: 500; cursor: pointer;
}
.preview-link:hover { text-decoration: underline; }
</style>
