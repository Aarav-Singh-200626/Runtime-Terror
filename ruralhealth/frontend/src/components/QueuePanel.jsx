import React from 'react'

export default function QueuePanel({ state }) {
  const queue = state?.queue || []
  const dispatches = state?.active_dispatches || {}

  return (
    <div className="grid grid-2">
      <div className="card">
        <h3>Live Priority Queue ({queue.length})</h3>
        {queue.length === 0 && <div className="small">Queue is empty — all requests allocated.</div>}
        {queue.map(r => (
          <div className="queue-item" key={r.id}>
            <div>
              <span className={`badge ${r.urgency}`}>{r.urgency}</span>
              <strong style={{ marginLeft: 8 }}>{r.id}</strong>
              <div className="small">
                {r.village_node} {r.specialty_required ? `· needs ${r.specialty_required}` : ''}
                {' '}· waited {r.wait_minutes.toFixed(1)}m · SLA left {r.sla_remaining_minutes.toFixed(1)}m
              </div>
              {r.notes && <div className="small" style={{ color: '#ff9d6b' }}>{r.notes}</div>}
            </div>
            <div className="small">priority={r.effective_priority.toFixed(0)}</div>
          </div>
        ))}
      </div>

      <div className="card">
        <h3>Active Dispatches ({Object.keys(dispatches).length})</h3>
        {Object.values(dispatches).length === 0 && <div className="small">No ambulances currently en route.</div>}
        {Object.values(dispatches).map(d => (
          <div className="queue-item" key={d.request_id}>
            <div>
              <strong>{d.request_id}</strong>
              <div className="small">Ambulance {d.ambulance_id} → {d.hospital_id}</div>
            </div>
            <div className="small">ETA {d.eta_minutes.toFixed(1)}m</div>
          </div>
        ))}
      </div>
    </div>
  )
}
