import React, { useState } from 'react'
import { closeRoad, openRoad, setCongestion, tick, resetSimulation, runScenario } from '../services/api'

export default function SimControls({ graph, state, onChanged, autoPlay, setAutoPlay }) {
  const [roadId, setRoadId] = useState('')
  const [congestionVal, setCongestionVal] = useState(2.0)
  const [activeScenario, setActiveScenario] = useState(null)
  const roads = graph?.roads || []
  const roadStatus = Object.fromEntries((state?.roads || []).map(r => [r.road_id, r.status]))
  const roadCong = Object.fromEntries((state?.roads || []).map(r => [r.road_id, r.congestion]))

  const doClose = async () => { if (roadId) { await closeRoad(roadId); onChanged() } }
  const doOpen = async () => { if (roadId) { await openRoad(roadId); onChanged() } }
  const doCongestion = async () => { if (roadId) { await setCongestion(roadId, congestionVal); onChanged() } }
  const doTick = async () => { await tick(2); onChanged() }
  const doReset = async () => { setActiveScenario(null); await resetSimulation(); onChanged() }

  const handleScenario = async (scId, title) => {
    setActiveScenario(title)
    await runScenario(scId)
    onChanged()
  }

  return (
    <div className="card">
      <h3>Simulation &amp; Traffic Controls</h3>

      {/* Interactive One-Click Demo Scenario Buttons */}
      <div style={{ marginBottom: 18, background: '#101626', border: '1px solid #1f2a44', borderRadius: 8, padding: 12 }}>
        <div style={{ fontSize: 12, fontWeight: 700, color: '#66ffcc', textTransform: 'uppercase', marginBottom: 8, letterSpacing: '0.05em' }}>
          🎯 Interactive 1-Click Demo Scenarios (Judge Showcase)
        </div>
        <div className="grid grid-2" style={{ gap: 8 }}>
          <button
            className="btn secondary scenario-btn"
            onClick={() => handleScenario('scenario-1', 'Scenario 1: Normal Traffic')}
            style={{ textAlign: 'left', padding: '8px 10px', fontSize: 12, borderLeft: '3px solid #66a3ff' }}
          >
            <strong>1️⃣ Normal Traffic: Cardiac Case</strong>
            <div className="small" style={{ color: '#8b93a7' }}>Hosp B rejected (no cardio). Hosp C chosen. A1 dispatched.</div>
          </button>

          <button
            className="btn secondary scenario-btn"
            onClick={() => handleScenario('scenario-2', 'Scenario 2: Heavy Congestion')}
            style={{ textAlign: 'left', padding: '8px 10px', fontSize: 12, borderLeft: '3px solid #ffb066' }}
          >
            <strong>2️⃣ Heavy Congestion Bypass</strong>
            <div className="small" style={{ color: '#8b93a7' }}>2.8x congestion on highway &rarr; Safest profile reroutes.</div>
          </button>

          <button
            className="btn secondary scenario-btn"
            onClick={() => handleScenario('scenario-3', 'Scenario 3: Road R3 Closure')}
            style={{ textAlign: 'left', padding: '8px 10px', fontSize: 12, borderLeft: '3px solid #ff6b6b' }}
          >
            <strong>3️⃣ Road Blocked: Dynamic A* Reroute</strong>
            <div className="small" style={{ color: '#8b93a7' }}>Road R3 closes mid-transit &rarr; A* calculates bypass ETA.</div>
          </button>

          <button
            className="btn secondary scenario-btn"
            onClick={() => handleScenario('scenario-4', 'Scenario 4: Anti-Starvation Aging')}
            style={{ textAlign: 'left', padding: '8px 10px', fontSize: 12, borderLeft: '3px solid #66ffcc' }}
          >
            <strong>4️⃣ Priority Anti-Starvation</strong>
            <div className="small" style={{ color: '#8b93a7' }}>Aged MEDIUM request overtakes fresh HIGH without starving.</div>
          </button>
        </div>

        {activeScenario && (
          <div className="small" style={{ marginTop: 8, color: '#66ffcc', fontStyle: 'italic' }}>
            Active Demonstration: {activeScenario}
          </div>
        )}
      </div>

      {/* Manual Road & Traffic Controls */}
      <label>Select Road Segment</label>
      <select value={roadId} onChange={e => setRoadId(e.target.value)}>
        <option value="">Select a road segment…</option>
        {roads.map(r => (
          <option key={r.road_id} value={r.road_id}>
            {r.road_id} ({r.from} ↔ {r.to}) — {roadStatus[r.road_id] || r.status} (Congestion: {roadCong[r.road_id] || r.congestion || 1.0}x)
          </option>
        ))}
      </select>

      <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
        <button className="btn danger" onClick={doClose} disabled={!roadId}>Close Road (Block)</button>
        <button className="btn secondary" onClick={doOpen} disabled={!roadId}>Reopen Road</button>
        <button className="btn secondary" onClick={doCongestion} disabled={!roadId}>Set 2.5x Congestion</button>
      </div>

      {/* Clock & Playback Controls */}
      <div style={{ marginTop: 16, display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <button className="btn" onClick={doTick}>Advance Sim Clock (+2 min)</button>
        <button className="btn secondary" onClick={() => setAutoPlay(!autoPlay)}>
          {autoPlay ? '⏸️ Pause Auto-Clock' : '▶️ Auto-Advance Clock'}
        </button>
        <button className="btn secondary" onClick={doReset}>🔄 Reset Simulation to Seed</button>
      </div>

      <div className="small" style={{ marginTop: 12, color: '#8b93a7' }}>
        Simulated Clock Time: <strong>{state?.now ? new Date(state.now).toLocaleTimeString() : '—'}</strong>
      </div>
    </div>
  )
}
