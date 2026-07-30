<script setup>
import { ref, reactive, onMounted, onUnmounted, nextTick, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getSessionState, submitAnswer, endSession } from '../api'
import { useSSE } from '../composables/useSSE'

const route = useRoute()
const router = useRouter()
const sessionId = route.params.sessionId

// Session info
const position = ref('')
const difficulty = ref('')
const status = ref('running')
const phase = ref('processing')

// Chat messages
const messages = ref([])
const chatRef = ref(null)

// Input
const inputText = ref('')
const sending = ref(false)
const canInput = computed(() => phase.value === 'awaiting_answer' && !sending.value)

// Thinking indicator
const thinking = ref(false)

// Progress
const currentIndex = ref(0)
const totalQuestions = ref(8)
const followupCount = ref(0)
const completedQuestions = ref([])

// Stats
const avgScore = ref(null)
const totalFollowups = ref(0)
const elapsedSeconds = ref(0)
const estimatedRemaining = ref(45)

// Timer
let timerInterval = null

// SSE
const { connect, disconnect, on } = useSSE(sessionId)

// Current streaming message
let streamingMsg = null

const posLabel = computed(() => position.value === 'ai_agent' ? 'AI Agent 开发' : 'Java 后端')
const diffLabel = computed(() => ({ junior: '初级', mid: '中级', senior: '高级' }[difficulty.value] || ''))

const progressPercent = computed(() => completedQuestions.value.length / totalQuestions.value)
const ringOffset = computed(() => 163.36 * (1 - progressPercent.value))

function formatTime(sec) {
  const m = String(Math.floor(sec / 60)).padStart(2, '0')
  const s = String(sec % 60).padStart(2, '0')
  return `${m}:${s}`
}

function scrollToBottom() {
  nextTick(() => {
    if (chatRef.value) {
      chatRef.value.scrollTop = chatRef.value.scrollHeight
    }
  })
}

function addMessage(msg) {
  messages.value.push(msg)
  scrollToBottom()
}

// SSE event handlers
function handleQuestionEvent(data) {
  // 收到任何 question 事件，说明面试官已响应，关闭思考态
  thinking.value = false

  if (data.type === 'token') {
    if (!streamingMsg || streamingMsg.msg_id !== data.msg_id) {
      streamingMsg = reactive({
        msg_id: data.msg_id,
        role: 'interviewer',
        content: '',
        messageType: 'question',
        questionIndex: currentIndex.value,
        followupRound: 0,
        streaming: true,
      })
      messages.value.push(streamingMsg)
    }
    streamingMsg.content += data.content
    scrollToBottom()
  } else if (data.type === 'done') {
    if (streamingMsg && streamingMsg.msg_id === data.msg_id) {
      // 流式结束：定稿
      streamingMsg.streaming = false
      streamingMsg.messageType = data.message_type || 'question'
      streamingMsg.questionIndex = data.question_index
      streamingMsg.followupRound = data.followup_round
      streamingMsg = null
    } else {
      // 无前置 token 事件（后端直接推送完整消息），直接添加
      streamingMsg = null
      addMessage({
        role: 'interviewer',
        messageType: data.message_type || 'question',
        content: data.content || '',
        questionIndex: data.question_index ?? currentIndex.value,
        followupRound: data.followup_round || 0,
        streaming: false,
      })
    }
    phase.value = 'awaiting_answer'
    scrollToBottom()
  }
}

function handleScoreEvent(data) {
  addMessage({
    role: 'system',
    messageType: 'score',
    content: data.comment,
    score: data,
    questionIndex: data.question_index,
  })
  // Update completed questions
  const existing = completedQuestions.value.find(q => q.index === data.question_index)
  if (existing) {
    existing.score = data.total
    existing.followup_used = data.followup_used
  } else {
    completedQuestions.value.push({
      index: data.question_index,
      question_id: data.question_id,
      score: data.total,
      followup_used: data.followup_used,
    })
  }
  updateStats()
}

function handleQuestionChange(data) {
  currentIndex.value = data.to_index
  updateStatsFromServer(data.stats)
}

function handleReportEvent(data) {
  status.value = 'completed'
  disconnect()
  router.push(`/report/${sessionId}`)
}

function handleServerError(data) {
  thinking.value = false
  addMessage({
    role: 'system',
    messageType: 'error',
    content: data.message || '服务异常，请重试',
  })
}

function updateStats() {
  const scores = completedQuestions.value.map(q => q.score).filter(s => s != null)
  if (scores.length > 0) {
    avgScore.value = (scores.reduce((a, b) => a + b, 0) / scores.length).toFixed(1)
  }
  totalFollowups.value = completedQuestions.value.reduce((sum, q) => sum + (q.followup_used || 0), 0)
}

function updateStatsFromServer(stats) {
  if (!stats) return
  if (stats.average_score != null) avgScore.value = stats.average_score.toFixed ? stats.average_score.toFixed(1) : stats.average_score
  if (stats.total_followups != null) totalFollowups.value = stats.total_followups
  if (stats.elapsed_seconds != null) elapsedSeconds.value = stats.elapsed_seconds
  if (stats.estimated_remaining_minutes != null) estimatedRemaining.value = stats.estimated_remaining_minutes
}

async function sendAnswer() {
  const text = inputText.value.trim()
  if (!text || !canInput.value) return

  inputText.value = ''
  sending.value = true
  phase.value = 'processing'
  thinking.value = true  // 立即展示思考态，SSE 收到响应后自动关闭

  addMessage({ role: 'user', messageType: 'answer', content: text })

  // 安全超时：90s 无响应则提示
  const safetyTimer = setTimeout(() => {
    if (thinking.value) {
      thinking.value = false
      phase.value = 'awaiting_answer'
      addMessage({ role: 'system', messageType: 'error', content: '响应超时，请重试或结束面试' })
    }
  }, 90000)

  try {
    await submitAnswer(sessionId, text)
    // POST 成功：图已执行完毕，SSE 轮询将推送结果
  } catch (e) {
    thinking.value = false
    phase.value = 'awaiting_answer'
    addMessage({ role: 'system', messageType: 'error', content: e.message || '提交失败' })
  } finally {
    sending.value = false
    clearTimeout(safetyTimer)
  }
}

async function handleEnd() {
  if (!confirm('确定结束面试？将生成已完成部分的报告。')) return
  try {
    await endSession(sessionId)
    disconnect()
    router.push(`/report/${sessionId}`)
  } catch (e) {
    alert(e.message || '结束面试失败')
  }
}

function handleKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    sendAnswer()
  }
}

async function restoreState() {
  try {
    const state = await getSessionState(sessionId)
    position.value = state.position
    difficulty.value = state.difficulty
    status.value = state.status
    phase.value = state.phase
    currentIndex.value = state.current_index
    totalQuestions.value = state.total_questions
    followupCount.value = state.followup_count
    completedQuestions.value = state.completed_questions || []

    if (state.stats) updateStatsFromServer(state.stats)

    // 消息由 SSE 初始推送恢复，此处不重复添加

    // If already finished, go to report
    if (state.status === 'completed' || state.status === 'interrupted') {
      router.push(`/report/${sessionId}`)
      return
    }
  } catch (e) {
    addMessage({ role: 'system', messageType: 'error', content: '恢复会话失败: ' + e.message })
  }
}

onMounted(async () => {
  // Register SSE handlers
  on('question', handleQuestionEvent)
  on('score', handleScoreEvent)
  on('question_change', handleQuestionChange)
  on('report', handleReportEvent)
  on('server_error', handleServerError)

  // Connect SSE
  connect()

  // Restore state
  await restoreState()

  // Start timer
  timerInterval = setInterval(() => {
    if (status.value === 'running') {
      elapsedSeconds.value++
    }
  }, 1000)
})

onUnmounted(() => {
  if (timerInterval) clearInterval(timerInterval)
  disconnect()
})
</script>

<template>
  <div class="interview-page">
    <!-- Topbar -->
    <div class="topbar">
      <div class="topbar-left">
        <div class="topbar-logo">迅问<span>.</span></div>
        <div class="topbar-meta">{{ posLabel }} · {{ diffLabel }}</div>
      </div>
      <div class="topbar-right">
        <button class="btn-end" @click="handleEnd">结束面试</button>
      </div>
    </div>

    <div class="main">
      <!-- Chat area -->
      <div class="chat-area">
        <div class="chat-messages" ref="chatRef">
          <div
            v-for="(msg, i) in messages"
            :key="i"
            class="msg"
            :class="msg.role === 'user' ? 'msg-user' : 'msg-interviewer'"
          >
            <!-- User message -->
            <template v-if="msg.role === 'user'">
              <div class="msg-header">我的回答</div>
              <div class="msg-bubble">{{ msg.content }}</div>
            </template>

            <!-- Interviewer message -->
            <template v-else-if="msg.role === 'interviewer'">
              <div class="msg-header">
                面试官 ·
                <template v-if="msg.messageType === 'followup'">追问 {{ msg.followupRound }}/2</template>
                <template v-else>第 {{ (msg.questionIndex || 0) + 1 }} 题</template>
              </div>
              <div class="msg-bubble">
                <span class="msg-tag" :class="msg.messageType === 'followup' ? 'tag-followup' : 'tag-question'">
                  {{ msg.messageType === 'followup' ? 'Follow-up' : `Question ${(msg.questionIndex || 0) + 1}/${totalQuestions}` }}
                </span>
                <p>{{ msg.content }}<span v-if="msg.streaming" class="cursor-blink">|</span></p>
              </div>
            </template>

            <!-- Score message -->
            <template v-else-if="msg.messageType === 'score'">
              <div class="msg-header">面试官 · 评分</div>
              <div class="msg-bubble">
                <span class="msg-tag tag-score">Score</span>
                <p>{{ msg.content }}</p>
                <div class="score-inline">本题得分：{{ msg.score?.total }} / 10</div>
              </div>
            </template>

            <!-- Error message -->
            <template v-else-if="msg.messageType === 'error'">
              <div class="msg-bubble error-bubble">{{ msg.content }}</div>
            </template>
          </div>

          <!-- Thinking indicator -->
          <div v-if="thinking" class="typing-indicator show">
            <div class="typing-dot"></div>
            <div class="typing-dot"></div>
            <div class="typing-dot"></div>
            <span class="thinking-text">面试官正在思考...</span>
          </div>
        </div>

        <!-- Input area -->
        <div class="chat-input-area">
          <div class="input-wrapper">
            <textarea
              class="chat-textarea"
              v-model="inputText"
              :placeholder="canInput ? '输入你的回答...（Enter 发送，Shift+Enter 换行）' : '等待面试官提问...'"
              :disabled="!canInput"
              rows="1"
              @keydown="handleKeydown"
            ></textarea>
            <button class="btn-send" :disabled="!canInput || !inputText.trim()" @click="sendAnswer" title="发送">➤</button>
          </div>
        </div>
      </div>

      <!-- Sidebar -->
      <div class="sidebar">
        <div class="sidebar-section">
          <h3>面试进度</h3>
          <div class="progress-ring-wrap">
            <div class="progress-ring">
              <svg width="64" height="64" viewBox="0 0 64 64">
                <circle class="ring-bg" cx="32" cy="32" r="26"/>
                <circle class="ring-fill" cx="32" cy="32" r="26" :style="{ strokeDashoffset: ringOffset }"/>
              </svg>
              <div class="ring-text">{{ currentIndex + 1 }}/{{ totalQuestions }}</div>
            </div>
            <div class="progress-detail">
              当前：<strong>第 {{ currentIndex + 1 }} 题</strong><br>
              追问层级：<strong style="color:var(--warning)">{{ followupCount }} / 2</strong><br>
              已完成：<strong>{{ completedQuestions.length }} 题</strong>
            </div>
          </div>
        </div>

        <div class="sidebar-section">
          <h3>实时数据</h3>
          <div class="stat-grid">
            <div class="stat-card accent"><div class="val">{{ avgScore || '—' }}</div><div class="label">当前均分</div></div>
            <div class="stat-card warning"><div class="val">{{ totalFollowups }}</div><div class="label">追问次数</div></div>
            <div class="stat-card success"><div class="val">{{ formatTime(elapsedSeconds) }}</div><div class="label">已用时长</div></div>
            <div class="stat-card"><div class="val" style="color:var(--text-primary)">~{{ estimatedRemaining }}</div><div class="label">预计剩余(分)</div></div>
          </div>
        </div>

        <div class="sidebar-section">
          <h3>题目进度</h3>
          <div class="q-list">
            <div
              v-for="i in totalQuestions"
              :key="i"
              class="q-item"
              :class="{
                done: completedQuestions.some(q => q.index === i - 1),
                current: currentIndex === i - 1 && !completedQuestions.some(q => q.index === i - 1),
                pending: currentIndex < i - 1 && !completedQuestions.some(q => q.index === i - 1),
              }"
            >
              <span class="q-dot"></span>
              第 {{ i }} 题
              <span class="q-score">{{ completedQuestions.find(q => q.index === i - 1)?.score || '' }}</span>
            </div>
          </div>
        </div>

        <div class="sidebar-section" style="margin-top:auto;">
          <div class="timer">
            <span>{{ formatTime(elapsedSeconds) }}</span>
            <span class="timer-label">/ 预计 45:00</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.interview-page { height: 100vh; overflow: hidden; display: flex; flex-direction: column; }

.topbar {
  height: 56px; background: var(--bg-surface); border-bottom: 1px solid var(--border);
  display: flex; align-items: center; justify-content: space-between; padding: 0 24px; flex-shrink: 0;
}
.topbar-left { display: flex; align-items: center; gap: 16px; }
.topbar-logo { font-size: 18px; font-weight: 700; letter-spacing: 1px; }
.topbar-logo span { color: var(--accent); }
.topbar-meta { font-size: 13px; color: var(--text-muted); padding-left: 16px; border-left: 1px solid var(--border); }
.topbar-right { display: flex; align-items: center; gap: 12px; }

.btn-end {
  padding: 8px 18px; border: 1px solid #ef4444; border-radius: 8px;
  background: transparent; color: #ef4444; font-size: 13px; font-weight: 500;
  cursor: pointer; transition: all 0.2s;
}
.btn-end:hover { background: rgba(239, 68, 68, 0.1); }

.main { display: flex; flex: 1; overflow: hidden; }

.chat-area { flex: 1; display: flex; flex-direction: column; border-right: 1px solid var(--border); }

.chat-messages {
  flex: 1; overflow-y: auto; padding: 28px 32px;
  display: flex; flex-direction: column; gap: 20px;
}

.msg { max-width: 78%; animation: fadeIn 0.4s ease; }
.msg-interviewer { align-self: flex-start; }
.msg-user { align-self: flex-end; }

.msg-header { font-size: 12px; color: var(--text-muted); margin-bottom: 6px; font-weight: 500; }
.msg-user .msg-header { text-align: right; }

.msg-bubble { padding: 14px 18px; border-radius: 12px; font-size: 14px; line-height: 1.7; }
.msg-interviewer .msg-bubble { background: var(--bg-elevated); border: 1px solid var(--border); border-top-left-radius: 4px; }
.msg-user .msg-bubble { background: var(--accent); color: #fff; border-top-right-radius: 4px; }

.error-bubble { background: rgba(248, 113, 113, 0.1); border: 1px solid rgba(248, 113, 113, 0.3); color: var(--danger); }

.msg-tag { display: inline-block; font-size: 11px; padding: 2px 8px; border-radius: 4px; margin-bottom: 8px; font-weight: 600; }
.tag-question { background: rgba(79, 140, 255, 0.15); color: var(--accent); }
.tag-followup { background: rgba(251, 191, 36, 0.12); color: var(--warning); }
.tag-score { background: rgba(52, 211, 153, 0.12); color: var(--success); }

.score-inline { margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--border); font-size: 13px; color: var(--success); font-weight: 500; }

.cursor-blink { animation: blink 1s infinite; color: var(--accent); font-weight: 700; }

.typing-indicator {
  align-self: flex-start; padding: 12px 18px; background: var(--bg-elevated);
  border: 1px solid var(--border); border-radius: 12px; border-top-left-radius: 4px;
  display: none; gap: 5px; align-items: center;
}
.typing-indicator.show { display: flex; }
.typing-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--text-muted); animation: blink 1.4s infinite; }
.typing-dot:nth-child(2) { animation-delay: 0.2s; }
.typing-dot:nth-child(3) { animation-delay: 0.4s; }
.thinking-text { font-size: 12px; color: var(--text-muted); margin-left: 8px; }

.chat-input-area { padding: 20px 32px; border-top: 1px solid var(--border); background: var(--bg-surface); }
.input-wrapper { display: flex; gap: 12px; align-items: flex-end; }

.chat-textarea {
  flex: 1; background: var(--bg-input); border: 1.5px solid var(--border); border-radius: 10px;
  padding: 14px 18px; color: var(--text-primary); font-size: 14px; line-height: 1.6;
  resize: none; height: 52px; max-height: 140px; font-family: inherit; transition: border-color 0.2s;
}
.chat-textarea:focus { outline: none; border-color: var(--accent); }
.chat-textarea::placeholder { color: var(--text-muted); }
.chat-textarea:disabled { opacity: 0.5; cursor: not-allowed; }

.btn-send {
  width: 52px; height: 52px; border: none; border-radius: 10px; background: var(--accent);
  color: #fff; font-size: 20px; cursor: pointer; transition: all 0.2s;
  display: flex; align-items: center; justify-content: center; flex-shrink: 0;
}
.btn-send:hover:not(:disabled) { background: var(--accent-hover); box-shadow: 0 2px 16px rgba(79, 140, 255, 0.3); }
.btn-send:disabled { opacity: 0.4; cursor: not-allowed; }

/* Sidebar */
.sidebar { width: 300px; background: var(--bg-surface); padding: 28px 24px; overflow-y: auto; display: flex; flex-direction: column; gap: 28px; }
.sidebar-section h3 { font-size: 12px; font-weight: 600; color: var(--text-muted); text-transform: uppercase; letter-spacing: 1px; margin-bottom: 14px; }

.progress-ring-wrap { display: flex; align-items: center; gap: 16px; margin-bottom: 8px; }
.progress-ring { position: relative; width: 64px; height: 64px; }
.progress-ring svg { transform: rotate(-90deg); }
.progress-ring .ring-bg { fill: none; stroke: var(--border); stroke-width: 5; }
.progress-ring .ring-fill { fill: none; stroke: var(--accent); stroke-width: 5; stroke-linecap: round; stroke-dasharray: 163.36; transition: stroke-dashoffset 0.6s ease; }
.progress-ring .ring-text { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font-size: 15px; font-weight: 700; color: var(--accent); }

.progress-detail { font-size: 13px; color: var(--text-secondary); line-height: 1.8; }
.progress-detail strong { color: var(--text-primary); }

.stat-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.stat-card { background: var(--bg-elevated); border: 1px solid var(--border); border-radius: 8px; padding: 14px; text-align: center; }
.stat-card .val { font-size: 20px; font-weight: 700; margin-bottom: 4px; }
.stat-card .label { font-size: 11px; color: var(--text-muted); }
.stat-card.accent .val { color: var(--accent); }
.stat-card.warning .val { color: var(--warning); }
.stat-card.success .val { color: var(--success); }

.q-list { display: flex; flex-direction: column; gap: 6px; }
.q-item { display: flex; align-items: center; gap: 10px; padding: 8px 12px; border-radius: 6px; font-size: 13px; color: var(--text-secondary); }
.q-item.done { color: var(--text-muted); }
.q-item.current { background: var(--accent-glow); color: var(--text-primary); font-weight: 500; }
.q-dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
.q-item.done .q-dot { background: var(--success); }
.q-item.current .q-dot { background: var(--accent); box-shadow: 0 0 6px var(--accent); }
.q-item.pending .q-dot { background: var(--border); }
.q-score { margin-left: auto; font-size: 12px; font-weight: 600; }
.q-item.done .q-score { color: var(--success); }

.timer { display: flex; align-items: center; gap: 8px; font-size: 22px; font-weight: 700; font-variant-numeric: tabular-nums; color: var(--text-primary); }
.timer-label { font-size: 12px; color: var(--text-muted); font-weight: 400; }
</style>
