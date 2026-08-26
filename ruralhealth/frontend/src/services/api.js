import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const BASE = `${API_URL}/api`

export const api = axios.create({ baseURL: BASE })

let lastLatency = 0.85
const latencyListeners = new Set()

export const subscribeLatency = (fn) => {
  latencyListeners.add(fn)
  fn(lastLatency)
  return () => latencyListeners.delete(fn)
}

api.interceptors.response.use((response) => {
  const timeHeader = response.headers['x-execution-time-ms'] || response.headers['X-Execution-Time-Ms']
  if (timeHeader) {
    lastLatency = parseFloat(timeHeader)
    latencyListeners.forEach(fn => fn(lastLatency))
  }
  return response
}, (error) => {
  return Promise.reject(error)
})

export const getGraph = () => api.get('/graph').then(r => r.data)
export const getState = () => api.get('/simulation/state').then(r => r.data)
export const getFacilities = () => api.get('/facilities').then(r => r.data)
export const getAmbulances = () => api.get('/ambulances').then(r => r.data)
export const getRequests = () => api.get('/requests').then(r => r.data)
export const getHistory = () => api.get('/history').then(r => r.data)
export const getDecision = (id) => api.get(`/decisions/${id}`).then(r => r.data)
export const getNetworkInfo = () => api.get('/network-info').then(r => r.data)
export const getAuditLogs = () => api.get('/logs').then(r => r.data)

export const createRequest = (payload) => api.post('/requests', payload).then(r => r.data)
export const aiEmergencyAgent = (payload) => api.post('/ai-emergency-agent', payload).then(r => r.data)
export const calculateRoute = (payload) => api.post('/route', payload).then(r => r.data)
export const runScenario = (id) => api.post(`/simulation/scenario/${id}`).then(r => r.data)

export const closeRoad = (roadId) => api.post(`/roads/${roadId}/close`).then(r => r.data)
export const openRoad = (roadId) => api.post(`/roads/${roadId}/open`).then(r => r.data)
export const setCongestion = (roadId, congestion) => api.post(`/roads/${roadId}/congestion`, { congestion }).then(r => r.data)

export const tick = (minutes = 1) => api.post('/simulation/tick', { minutes }).then(r => r.data)
export const resetSimulation = () => api.post('/simulation/reset').then(r => r.data)
export const loadDemoScenario = () => api.post('/simulation/demo-scenario').then(r => r.data)

export function connectLive(onMessage) {
  const apiHost = (import.meta.env.VITE_API_URL || 'http://localhost:8000')
    .replace('http://', '')
    .replace('https://', '')
  const wsProto = (import.meta.env.VITE_API_URL || '').startsWith('https') ? 'wss' : 'ws'
  const wsUrl = `${wsProto}://${apiHost}/simulation/live`
  let ws
  try {
    ws = new WebSocket(wsUrl)
    ws.onmessage = (ev) => {
      try { onMessage(JSON.parse(ev.data)) } catch (e) { /* ignore */ }
    }
  } catch (e) {
    ws = null
  }
  return ws
}
