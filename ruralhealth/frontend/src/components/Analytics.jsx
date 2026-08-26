import React from 'react'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts'

export default function Analytics({ state }) {
  const m = state?.metrics || {}
  const ambulances = Object.values(state?.ambulances || {})
  const utilData = [
    { name: 'Available', value: ambulances.filter(a => a.status === 'AVAILABLE').length },
    { name: 'Dispatched', value: ambulances.filter(a => a.status === 'DISPATCHED').length },
    { name: 'En Route', value: ambulances.filter(a => a.status === 'EN_ROUTE').length },
  ]
  const perf = [
    { name: 'Avg Response (min)', value: +(m.avg_response_time || 0).toFixed(1) },
    { name: 'Avg Wait (min)', value: +(m.avg_wait_time || 0).toFixed(1) },
  ]

  return (
    <div>
      <div className="grid grid-4">
        <div className="card">
          <h3>Requests Completed</h3>
          <div className="stat-value">{m.requests_completed ?? 0}</div>
        </div>
        <div className="card">
          <h3>SLA Violations</h3>
          <div className="stat-value">{m.sla_violations ?? 0}</div>
        </div>
        <div className="card">
          <h3>Ambulance Utilization</h3>
          <div className="stat-value">{((m.ambulance_utilization ?? 0) * 100).toFixed(0)}%</div>
        </div>
        <div className="card">
          <h3>Resolution Rate</h3>
          <div className="stat-value">
            {m.requests_completed ? (100 * (m.requests_completed - m.sla_violations) / m.requests_completed).toFixed(0) : 0}%
          </div>
          <div className="stat-label">completed within SLA</div>
        </div>
      </div>

      <div className="grid grid-2" style={{ marginTop: 14 }}>
        <div className="card" style={{ height: 280 }}>
          <h3>Response / Wait Time</h3>
          <ResponsiveContainer width="100%" height="85%">
            <BarChart data={perf}>
              <CartesianGrid stroke="#232c42" />
              <XAxis dataKey="name" stroke="#8b93a7" fontSize={11} />
              <YAxis stroke="#8b93a7" fontSize={11} />
              <Tooltip contentStyle={{ background: '#161d2f', border: '1px solid #232c42' }} />
              <Bar dataKey="value" fill="#4d7cfe" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="card" style={{ height: 280 }}>
          <h3>Ambulance Fleet Status</h3>
          <ResponsiveContainer width="100%" height="85%">
            <BarChart data={utilData}>
              <CartesianGrid stroke="#232c42" />
              <XAxis dataKey="name" stroke="#8b93a7" fontSize={11} />
              <YAxis stroke="#8b93a7" fontSize={11} allowDecimals={false} />
              <Tooltip contentStyle={{ background: '#161d2f', border: '1px solid #232c42' }} />
              <Bar dataKey="value" fill="#66ffcc" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  )
}
