<script setup>
import { ref, onMounted, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getReport, getMessages } from '../api'

const route = useRoute()
const router = useRouter()
const sessionId = route.params.sessionId

const loading = ref(true)
const error = ref('')
const report = ref(null)

// Messages modal
const showMessages = ref(false)
const messagesLoading = ref(false)
const messages = ref([])

const posLabel = computed(() => report.value?.position === 'ai_agent' ? 'AI Agent 开发' : 'Java 后端')
const diffLabel = computed(() => ({ junior: '初级', mid: '中级', senior: '高级' }[report.value?.difficulty] || ''))

function formatDuration(sec) {
  if (!sec) return '—'
  return Math.round(sec / 60) + ' 分钟'
}

function formatDate(iso) {
  if (!iso) return ''
  return iso.slice(0, 10)
}

function dimClass(val) {
  if (val >= 8) return 'high'
  if (val >= 6.5) return 'mid'
  return 'low'
}

function dimColor(val) {
  if (val >= 8) return 'var(--success)'
  if (val >= 6.5) return 'var(--accent)'
  return 'var(--warning)'
}

function scoreClass(val) {
  if (val >= 8) return 's-high'
  if (val >= 6.5) return 's-mid'
  return 's-low'
}

const dimensions = computed(() => {
  if (!report.value?.dimensions) return []
  const d = report.value.dimensions
  return [
    { label: '基础知识', value: d.knowledge },
    { label: '原理深度', value: d.depth },
    { label: '实战经验', value: d.practice },
    { label: '表达逻辑', value: d.expression },
  ]
})

async function loadReport() {
  loading.value = true
  error.value = ''
  try {
    report.value = await getReport(sessionId)
  } catch (e) {
    error.value = e.message || '加载报告失败'
  } finally {
    loading.value = false
  }
}

async function loadMessages() {
  showMessages.value = true
  messagesLoading.value = true
  try {
    const data = await getMessages(sessionId)
    messages.value = data.messages || []
  } catch (e) {
    messages.value = []
  } finally {
    messagesLoading.value = false
  }
}

function goStart() {
  router.push('/')
}

onMounted(loadReport)
</script>

<template>
  <div class="report-page">
    <!-- Loading -->
    <div v-if="loading" class="loading-state">
      <div class="loading-spinner"></div>
      <p>加载报告中...</p>
    </div>

    <!-- Error -->
    <div v-else-if="error" class="error-state">
      <p>{{ error }}</p>
      <button class="btn btn-primary" @click="loadReport">重试</button>
      <button class="btn btn-ghost" @click="goStart">返回首页</button>
    </div>

    <!-- Report content -->
    <div v-else-if="report" class="container">
      <div class="report-header">
        <div class="logo">迅问<span>.</span></div>
        <h1>面试评估报告</h1>
        <div class="meta">
          {{ posLabel }} · {{ diffLabel }} · {{ formatDate(report.created_at) }} ·
          用时 {{ formatDuration(report.duration_seconds) }} ·
          {{ report.questions_answered }}/{{ report.total_questions }} 题{{ report.completed ? '完成' : '（中断）' }}
        </div>
      </div>

      <!-- Score hero -->
      <div class="score-hero">
        <div class="total-score">
          <div class="number">{{ report.total_score }}<span class="suffix"> / 10</span></div>
          <div class="label">综合得分</div>
          <div class="grade">{{ report.grade }}</div>
        </div>
        <div class="score-divider"></div>
        <div class="dimensions">
          <div v-for="dim in dimensions" :key="dim.label" class="dim-item">
            <span class="dim-label">{{ dim.label }}</span>
            <div class="dim-bar">
              <div class="dim-bar-fill" :class="dimClass(dim.value)" :style="{ width: dim.value * 10 + '%' }"></div>
            </div>
            <span class="dim-score" :style="{ color: dimColor(dim.value) }">{{ dim.value }}</span>
          </div>
        </div>
      </div>

      <!-- Summary -->
      <div v-if="report.summary" class="section-title">总评</div>
      <div v-if="report.summary" class="summary-block">{{ report.summary }}</div>

      <!-- Per-question breakdown -->
      <div class="section-title">逐题点评</div>
      <div v-for="qs in report.question_scores" :key="qs.question_index" class="q-card">
        <div class="q-card-header">
          <div class="q-card-title">
            <span class="q-num">Q{{ qs.question_index + 1 }}</span>{{ qs.text }}
          </div>
          <div class="q-card-score" :class="scoreClass(qs.total)">{{ qs.total }}</div>
        </div>
        <div class="q-card-comment">{{ qs.comment }}</div>
        <div class="q-card-tags">
          <span v-if="qs.followup_used > 0" class="q-tag followup">追问 {{ qs.followup_used }} 次</span>
          <span v-if="qs.dimension_tag" class="q-tag">{{ qs.dimension_tag }}</span>
        </div>
      </div>

      <!-- Suggestions -->
      <div v-if="report.suggestions && report.suggestions.length" class="section-title">改进建议</div>
      <div v-if="report.suggestions && report.suggestions.length" class="suggestions">
        <div v-for="(sug, i) in report.suggestions" :key="i" class="suggestion-item">
          <div class="suggestion-num">{{ i + 1 }}</div>
          <div class="suggestion-text">{{ sug }}</div>
        </div>
      </div>

      <!-- Actions -->
      <div class="report-actions">
        <button class="btn btn-primary" @click="goStart">再来一次</button>
        <button class="btn btn-ghost" @click="loadMessages">回顾面试过程</button>
      </div>
    </div>

    <!-- Messages modal -->
    <div v-if="showMessages" class="modal-overlay" @click.self="showMessages = false">
      <div class="modal-content">
        <div class="modal-header">
          <h3>面试对话记录</h3>
          <button class="modal-close" @click="showMessages = false">✕</button>
        </div>
        <div class="modal-body">
          <div v-if="messagesLoading" class="loading-state"><p>加载中...</p></div>
          <div v-else-if="messages.length === 0" class="empty-state">暂无对话记录</div>
          <div v-else class="msg-list">
            <div v-for="msg in messages" :key="msg.msg_id" class="msg-record" :class="'role-' + msg.role">
              <div class="msg-record-header">
                <span class="msg-role">{{ msg.role === 'interviewer' ? '面试官' : msg.role === 'user' ? '我' : '系统' }}</span>
                <span v-if="msg.message_type === 'followup'" class="msg-type-tag">追问</span>
                <span v-if="msg.message_type === 'score'" class="msg-type-tag score">评分</span>
              </div>
              <div class="msg-record-content">{{ msg.content }}</div>
              <div v-if="msg.score" class="msg-record-score">得分：{{ msg.score.total }} / 10</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.report-page { min-height: 100vh; padding: 40px 20px 80px; }

.container { max-width: 860px; margin: 0 auto; }

.loading-state, .error-state {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  min-height: 50vh; gap: 16px; color: var(--text-secondary);
}
.loading-spinner {
  width: 36px; height: 36px; border: 3px solid var(--border);
  border-top-color: var(--accent); border-radius: 50%; animation: spin 0.8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

.report-header { text-align: center; margin-bottom: 48px; }
.report-header .logo { font-size: 16px; font-weight: 700; color: var(--text-muted); letter-spacing: 1px; margin-bottom: 20px; }
.report-header .logo span { color: var(--accent); }
.report-header h1 { font-size: 26px; font-weight: 700; margin-bottom: 8px; }
.report-header .meta { font-size: 14px; color: var(--text-secondary); }

.score-hero {
  display: flex; align-items: center; justify-content: center; gap: 48px;
  background: var(--bg-surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 40px; margin-bottom: 32px;
}

.total-score { text-align: center; }
.total-score .number { font-size: 72px; font-weight: 800; color: var(--accent); line-height: 1; }
.total-score .suffix { font-size: 24px; color: var(--text-muted); font-weight: 400; }
.total-score .label { font-size: 14px; color: var(--text-secondary); margin-top: 8px; }
.total-score .grade {
  display: inline-block; margin-top: 12px; padding: 4px 14px; border-radius: 20px;
  font-size: 13px; font-weight: 600; background: rgba(52, 211, 153, 0.12); color: var(--success);
}

.score-divider { width: 1px; height: 100px; background: var(--border); }

.dimensions { display: flex; flex-direction: column; gap: 18px; min-width: 320px; }
.dim-item { display: flex; align-items: center; gap: 14px; }
.dim-label { width: 72px; font-size: 13px; color: var(--text-secondary); flex-shrink: 0; }
.dim-bar { flex: 1; height: 8px; background: var(--bg-elevated); border-radius: 4px; overflow: hidden; }
.dim-bar-fill { height: 100%; border-radius: 4px; transition: width 0.6s ease; }
.dim-bar-fill.high { background: var(--success); }
.dim-bar-fill.mid { background: var(--accent); }
.dim-bar-fill.low { background: var(--warning); }
.dim-score { width: 36px; text-align: right; font-size: 14px; font-weight: 700; flex-shrink: 0; }

.section-title {
  font-size: 18px; font-weight: 700; margin: 40px 0 20px;
  padding-left: 14px; border-left: 3px solid var(--accent);
}

.summary-block {
  background: var(--bg-surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 24px; font-size: 14px; line-height: 1.8; color: var(--text-secondary);
}

.q-card {
  background: var(--bg-surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 24px; margin-bottom: 14px; transition: border-color 0.2s;
}
.q-card:hover { border-color: var(--border-hover); }

.q-card-header { display: flex; align-items: flex-start; justify-content: space-between; margin-bottom: 12px; }
.q-card-title { font-size: 14px; font-weight: 600; line-height: 1.5; flex: 1; padding-right: 16px; }
.q-card-title .q-num { color: var(--accent); font-weight: 700; margin-right: 8px; }

.q-card-score {
  flex-shrink: 0; width: 44px; height: 44px; border-radius: 10px;
  display: flex; align-items: center; justify-content: center; font-size: 18px; font-weight: 800;
}
.q-card-score.s-high { background: rgba(52, 211, 153, 0.12); color: var(--success); }
.q-card-score.s-mid { background: rgba(79, 140, 255, 0.12); color: var(--accent); }
.q-card-score.s-low { background: rgba(251, 191, 36, 0.12); color: var(--warning); }

.q-card-comment {
  font-size: 13px; color: var(--text-secondary); line-height: 1.7;
  padding: 12px 16px; background: var(--bg-elevated); border-radius: 8px;
}

.q-card-tags { display: flex; gap: 8px; margin-top: 12px; }
.q-tag {
  font-size: 11px; padding: 3px 10px; border-radius: 4px;
  background: var(--bg-elevated); border: 1px solid var(--border); color: var(--text-muted);
}
.q-tag.followup { border-color: rgba(251, 191, 36, 0.3); color: var(--warning); }

.suggestions {
  background: var(--bg-surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 28px;
}
.suggestion-item { display: flex; gap: 14px; padding: 16px 0; border-bottom: 1px solid var(--border); }
.suggestion-item:last-child { border-bottom: none; padding-bottom: 0; }
.suggestion-item:first-child { padding-top: 0; }
.suggestion-num {
  width: 28px; height: 28px; border-radius: 8px; background: var(--accent-glow);
  color: var(--accent); font-size: 13px; font-weight: 700;
  display: flex; align-items: center; justify-content: center; flex-shrink: 0; margin-top: 2px;
}
.suggestion-text { font-size: 14px; line-height: 1.7; color: var(--text-secondary); }

.report-actions { display: flex; justify-content: center; gap: 16px; margin-top: 48px; }
.btn {
  padding: 14px 32px; border-radius: 10px; font-size: 15px; font-weight: 600;
  cursor: pointer; transition: all 0.2s; text-decoration: none; display: inline-block; border: none;
}
.btn-primary { background: var(--accent); color: #fff; }
.btn-primary:hover { background: var(--accent-hover); box-shadow: 0 4px 20px rgba(79, 140, 255, 0.3); }
.btn-ghost { background: transparent; color: var(--text-secondary); border: 1px solid var(--border); }
.btn-ghost:hover { border-color: var(--border-hover); color: var(--text-primary); }

/* Modal */
.modal-overlay {
  position: fixed; inset: 0; background: rgba(0,0,0,0.7); z-index: 1000;
  display: flex; align-items: center; justify-content: center; padding: 40px;
}
.modal-content {
  background: var(--bg-surface); border: 1px solid var(--border); border-radius: var(--radius);
  width: 100%; max-width: 700px; max-height: 80vh; display: flex; flex-direction: column;
}
.modal-header {
  display: flex; justify-content: space-between; align-items: center;
  padding: 20px 24px; border-bottom: 1px solid var(--border);
}
.modal-header h3 { font-size: 16px; font-weight: 600; }
.modal-close { background: none; border: none; color: var(--text-muted); font-size: 18px; cursor: pointer; }
.modal-close:hover { color: var(--text-primary); }
.modal-body { padding: 24px; overflow-y: auto; flex: 1; }

.msg-list { display: flex; flex-direction: column; gap: 16px; }
.msg-record { padding: 14px 18px; border-radius: 10px; background: var(--bg-elevated); border: 1px solid var(--border); }
.msg-record.role-user { border-color: rgba(79, 140, 255, 0.3); }
.msg-record-header { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.msg-role { font-size: 12px; font-weight: 600; color: var(--text-muted); }
.msg-type-tag { font-size: 10px; padding: 1px 6px; border-radius: 3px; background: rgba(251, 191, 36, 0.12); color: var(--warning); }
.msg-type-tag.score { background: rgba(52, 211, 153, 0.12); color: var(--success); }
.msg-record-content { font-size: 13px; line-height: 1.7; color: var(--text-secondary); }
.msg-record-score { margin-top: 8px; font-size: 12px; color: var(--success); font-weight: 600; }

.empty-state { text-align: center; padding: 40px; color: var(--text-muted); }
</style>
