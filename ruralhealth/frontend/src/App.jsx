import React, { useEffect, useRef, useState, useCallback } from 'react'
import MapView from './map/MapView.jsx'
import Dashboard from './dashboard/Dashboard.jsx'
import QueuePanel from './components/QueuePanel.jsx'
import DecisionLog from './components/DecisionLog.jsx'
import Analytics from './components/Analytics.jsx'
import EmergencyForm from './components/EmergencyForm.jsx'
import SimControls from './components/SimControls.jsx'
import AIEmergencyAgent from './components/AIEmergencyAgent.jsx'
import { getGraph, getState, connectLive, tick, subscribeLatency } from './services/api'

const TABS = [
  { id: 'map', label: '🗺️ Command Center & Map' },
  { id: 'dashboard', label: '📊 Operations & Queue' },
  { id: 'sim', label: '🎯 Scenarios & Controls' },
  { id: 'analytics', label: '📜 Decisions & Analytics' },
]

export default function App() {
  const [tab, setTab] = useState('map')
  const [graph, setGraph] = useState(null)
  const [state, setState] = useState(null)
  const [autoPlay, setAutoPlay] = useState(false)
  const [latency, setLatency] = useState(0.85)
  const wsRef = useRef(null)

  const refresh = useCallback(async () => {
    try {
      const s = await getState()
      setState(s)
    } catch (e) {
      /* ignore */
    }
  }, [])

  useEffect(() => {
    getGraph().then(setGraph).catch(() => {})
    refresh()

    const unsub = subscribeLatency(l => setLatency(l))
    const ws = connectLive((msg) => setState(msg))
    wsRef.current = ws

    const poll = setInterval(() => { refresh() }, 3000)
    return () => {
      clearInterval(poll)
      unsub()
      if (ws) ws.close()
    }
  }, [refresh])

  useEffect(() => {
    if (!autoPlay) return
    const t = setInterval(async () => {
      await tick(2)
      refresh()
    }, 2500)
    return () => clearInterval(t)
  }, [autoPlay, refresh])

  const counters = state?.counters || {
    active_requests: Object.keys(state?.active_dispatches || {}).length,
    queued_requests: (state?.queue || []).length,
    dispatched_ambulances: Object.values(state?.ambulances || {}).filter(a => a.status === 'DISPATCHED').length,
    free_beds_total: Object.values(state?.facilities || {}).reduce((acc, f) => acc + (f.beds_available || 0), 0),
  }

  return (
    <div className="app-shell">
      {/* Sleek, Compact Top Navigation Bar */}
      <header className="topbar">
        <div className="topbar-left">
          <div className="app-title">
            <span className="title-icon">🏥</span>
            <span className="title-text">Rural Healthcare Dispatch Engine</span>
          </div>
          <div className="live-pill">
            <span className="pulse-dot"></span> LIVE SYSTEM
          </div>
        </div>

        {/* Global Live Counters & Performance Badge */}
        <div className="topbar-right">
          <div className="counter-pill">
            <span>Active: <strong>{counters.active_requests}</strong></span>
            <span className="sep">·</span>
            <span>Queued: <strong>{counters.queued_requests}</strong></span>
            <span className="sep">·</span>
            <span>Dispatched: <strong>{counters.dispatched_ambulances}</strong></span>
            <span className="sep">·</span>
            <span>Free Beds: <strong>{counters.free_beds_total}</strong></span>
          </div>

          <div className="latency-badge" title="FastAPI A* Graph Calculation Latency">
            ⚡ {latency.toFixed(2)} ms
          </div>

          <div className="clock-badge">
            🕒 {state?.now ? new Date(state.now).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—'}
          </div>
        </div>
      </header>

      {/* Simplified, Compact Tabs */}
      <nav className="tab-nav">
        {TABS.map(t => (
          <button
            key={t.id}
            className={`tab-btn ${tab === t.id ? 'active' : ''}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </nav>

      {/* Main View Area */}
      <main className="main-content">
        {/* Tab 1: Command Center (Full Map + Floating Bottom-Right AI Voice Dispatcher) */}
        {tab === 'map' && (
          <div className="map-view-container">
            <MapView graph={graph} state={state} />

            {/* Floating Bottom-Right Conversational AI Voice Agent */}
            <AIEmergencyAgent graph={graph} onDispatched={refresh} isFloating={true} />
          </div>
        )}

        {/* Tab 2: Operations & Queue (Dashboard + Live Queue + Emergency Intake Form) */}
        {tab === 'dashboard' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <Dashboard state={state} />
            <div className="grid grid-2" style={{ gap: 16 }}>
              <QueuePanel state={state} onUpdated={refresh} />
              <EmergencyForm graph={graph} onCreated={refresh} />
            </div>
          </div>
        )}

        {/* Tab 3: Scenarios & Controls (1-Click Presets + Road Toggles) */}
        {tab === 'sim' && (
          <div className="grid grid-2" style={{ gap: 16 }}>
            <SimControls
              graph={graph}
              state={state}
              onChanged={refresh}
              autoPlay={autoPlay}
              setAutoPlay={setAutoPlay}
            />
            <QueuePanel state={state} onUpdated={refresh} />
          </div>
        )}

        {/* Tab 4: Decisions & Analytics (Explainability Log + Performance SLA Charts) */}
        {tab === 'analytics' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <Analytics state={state} />
            <DecisionLog state={state} />
          </div>
        )}
      </main>
    </div>
  )
}
