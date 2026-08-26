import React from 'react'

export default function Dashboard({ state }) {
  if (!state) return <div className="card">Loading...</div>
  const m = state.metrics || {}
  const facilities = Object.values(state.facilities || {})
  const ambulances = Object.values(state.ambulances || {})
  const closedRoads = (state.roads || []).filter(r => r.status === 'CLOSED')
  const medicineAlerts = facilities.flatMap(f =>
    Object.entries(f.medicines || {}).filter(([, qty]) => qty <= 5)
      .map(([med, qty]) => ({ facility: f.name, med, qty }))
  )

  return (
    <div>
      <div className="grid grid-4">
        <div className="card">
          <h3>Active Emergencies</h3>
          <div className="stat-value">{m.active_requests ?? 0}</div>
          <div className="stat-label">currently dispatched</div>
        </div>
        <div className="card">
          <h3>Available Ambulances</h3>
          <div className="stat-value">{ambulances.filter(a => a.status === 'AVAILABLE').length} / {ambulances.length}</div>
          <div className="stat-label">fleet-wide</div>
        </div>
        <div className="card">
          <h3>Queue Length</h3>
          <div className="stat-value">{m.queue_length ?? 0}</div>
          <div className="stat-label">awaiting resource allocation</div>
        </div>
        <div className="card">
          <h3>Avg Response Time</h3>
          <div className="stat-value">{(m.avg_response_time ?? 0).toFixed(1)}m</div>
          <div className="stat-label">travel + wait, completed requests</div>
        </div>
      </div>

      <div className="grid grid-3" style={{ marginTop: 14 }}>
        <div className="card">
          <h3>Hospitals & Clinics</h3>
          <table>
            <thead><tr><th>Facility</th><th>Beds</th><th>Specialists</th></tr></thead>
            <tbody>
              {facilities.map(f => (
                <tr key={f.id}>
                  <td>{f.name}</td>
                  <td>{f.beds_available}/{f.beds_total}</td>
                  <td className="small">{Object.entries(f.specialists || {}).map(([k, v]) => `${k}:${v}`).join(', ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card">
          <h3>Active Road Closures</h3>
          {closedRoads.length === 0 && <div className="small">No closures currently active.</div>}
          <table>
            <tbody>
              {closedRoads.map(r => (
                <tr key={r.road_id}>
                  <td>{r.road_id}</td>
                  <td><span className="badge CLOSED">CLOSED</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card">
          <h3>Medicine Alerts (&le;5 units)</h3>
          {medicineAlerts.length === 0 && <div className="small">All stock levels healthy.</div>}
          <table>
            <tbody>
              {medicineAlerts.map((a, i) => (
                <tr key={i}>
                  <td>{a.facility}</td>
                  <td>{a.med}</td>
                  <td>{a.qty}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
