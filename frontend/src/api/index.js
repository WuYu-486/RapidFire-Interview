const BASE = '/api'

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  const json = await res.json()
  if (json.code !== 0) {
    const err = new Error(json.message || '请求失败')
    err.code = json.code
    throw err
  }
  return json.data
}

export function createSession(position, difficulty) {
  return request('/sessions', {
    method: 'POST',
    body: JSON.stringify({ position, difficulty }),
  })
}

export function getSessionState(sessionId) {
  return request(`/sessions/${sessionId}/state`)
}

export function submitAnswer(sessionId, answer) {
  return request(`/sessions/${sessionId}/answer`, {
    method: 'POST',
    body: JSON.stringify({ answer }),
  })
}

export function endSession(sessionId) {
  return request(`/sessions/${sessionId}/end`, { method: 'POST' })
}

export function getReport(sessionId) {
  return request(`/sessions/${sessionId}/report`)
}

export function getMessages(sessionId) {
  return request(`/sessions/${sessionId}/messages`)
}

export function listSessions(limit = 20, offset = 0) {
  return request(`/sessions?limit=${limit}&offset=${offset}`)
}
