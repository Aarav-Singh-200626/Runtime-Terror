import React from 'react'

export default function DecisionLog({ state }) {
  const log = [...(state?.log || [])].reverse()
  return (
    <div className="card">
      <h3>Decision Log &amp; Event Stream</h3>
      <div style={{ maxHeight: '70vh', overflowY: 'auto' }}>
        {log.length === 0 && <div className="small">No events yet — create an emergency to begin.</div>}
        {log.map((l, i) => (
          <div className={`log-entry ${l.level}`} key={i}>
            <div className="title">
              {new Date(l.timestamp).toLocaleTimeString()} — {l.title}
            </div>
            <div className="detail">{l.detail}</div>
          </div>
        ))}
      </div>
    </div>
  )
}
