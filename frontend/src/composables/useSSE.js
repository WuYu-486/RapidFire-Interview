import { ref, onUnmounted } from 'vue'

export function useSSE(sessionId) {
  const connected = ref(false)
  const error = ref(null)
  let eventSource = null
  const listeners = {}

  function on(event, handler) {
    if (!listeners[event]) listeners[event] = []
    listeners[event].push(handler)
  }

  function emit(event, data) {
    if (listeners[event]) {
      listeners[event].forEach(fn => fn(data))
    }
  }

  function connect() {
    if (eventSource) return
    const url = `/api/sessions/${sessionId}/stream`
    eventSource = new EventSource(url)

    eventSource.onopen = () => {
      connected.value = true
      error.value = null
    }

    eventSource.onerror = () => {
      connected.value = false
      error.value = 'SSE 连接断开'
    }

    eventSource.addEventListener('question', (e) => {
      emit('question', JSON.parse(e.data))
    })

    eventSource.addEventListener('score', (e) => {
      emit('score', JSON.parse(e.data))
    })

    eventSource.addEventListener('question_change', (e) => {
      emit('question_change', JSON.parse(e.data))
    })

    eventSource.addEventListener('report', (e) => {
      emit('report', JSON.parse(e.data))
    })

    eventSource.addEventListener('error', (e) => {
      if (e.data) {
        emit('server_error', JSON.parse(e.data))
      }
    })

    eventSource.addEventListener('heartbeat', () => {
      // keep-alive, no action needed
    })
  }

  function disconnect() {
    if (eventSource) {
      eventSource.close()
      eventSource = null
      connected.value = false
    }
  }

  onUnmounted(disconnect)

  return { connected, error, connect, disconnect, on }
}
