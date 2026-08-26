import React, { useEffect, useRef, useState, useCallback } from 'react'
import MapView from './map/MapView.jsx'
import Dashboard from './dashboard/Dashboard.jsx'
import QueuePanel from './components/QueuePanel.jsx'
import DecisionLog from './components/DecisionLog.jsx'
import Analytics from './components/Analytics.jsx'
import EmergencyForm from './components/EmergencyForm.jsx'
import SimControls from './components/SimControls.jsx'
import AIEmergencyAgent from './components/AIEmergencyAgent.jsx'
import { getGraph, getState, connectLive, tick, subscribeLatency, runScenario } from './services/api'

const TABS = [
  'Dashboard',
  'Map View',
  'Create Emergency',
  '🎙️ AI Voice Agent',
  'Live Simulation',
  'Decision Log',
  'Analytics'
]

export default function App() {
  const [tab, setTab] = useState('Dashboard')
  const [graph, setGraph] = useState(null)
  const [state, setState] = useState(null)
  const [autoPlay, setAutoPlay] = useState(false)
  const [latency, setLatency] = useState(1.2)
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
      {/* Top Header with Live Counter Badge & Performance Latency */}
      <div className="topbar">
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <h1 style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span>🏥</span> Rural Healthcare Dispatch &amp; Routing Engine
          </h1>
          <span className="live-status-pill">
            <span className="pulse-dot"></span> LIVE SYSTEM
          </span>
        </div>

        {/* Global Real-Time Counters Badge */}
        <div className="status-badge-container">
          <div className="status-counter-badge">
            <span>📋 Active: <strong>{counters.active_requests}</strong></span>
            <span className="sep">|</span>
            <span>⏳ Queued: <strong>{counters.queued_requests}</strong></span>
            <span className="sep">|</span>
            <span>🚑 Dispatched: <strong>{counters.dispatched_ambulances}</strong></span>
            <span className="sep">|</span>
            <span>🛏️ Free Beds: <strong>{counters.free_beds_total}</strong></span>
          </div>

          {/* Latency Performance Indicator */}
          <div className="latency-badge" title="FastAPI Graph Calculation Response Time">
            ⚡ {latency.toFixed(2)} ms
          </div>

          <div className="clock">
            {state?.now ? new Date(state.now).toLocaleTimeString() : 'Connecting…'}
          </div>
        </div>
      </div>

      {/* Tab Navigation */}
      <div className="tabs">
        {TABS.map(t => (
          <button
            key={t}
            className={tab === t ? 'active' : ''}
            onClick={() => setTab(t)}
          >
            {t}
          </button>
        ))}
      </div>

      {/* Main View Area */}
      <div className="main-area">
        {tab === 'Dashboard' && (
          <div>
            <Dashboard state={state} />
          </div>
        )}

        {tab === 'Map View' && (
          <div style={{ height: 'calc(100vh - 140px)', width: '100%' }}>
            <MapView graph={graph} state={state} />
          </div>
        )}

        {tab === 'Create Emergency' && (
          <EmergencyForm graph={graph} onCreated={refresh} />
        )}

        {tab === '🎙️ AI Voice Agent' && (
          <AIEmergencyAgent graph={graph} onDispatched={refresh} />
        )}

        {tab === 'Live Simulation' && (
          <div className="grid grid-2" style={{ gap: 16 }}>
            <QueuePanel state={state} onUpdated={refresh} />
            <SimControls
              graph={graph}
              state={state}
              onChanged={refresh}
              autoPlay={autoPlay}
              setAutoPlay={setAutoPlay}
            />
          </div>
        )}

        {tab === 'Decision Log' && (
          <DecisionLog state={state} />
        )}

        {tab === 'Analytics' && (
          <Analytics state={state} />
        )}
      </div>
    </div>
  )
}
