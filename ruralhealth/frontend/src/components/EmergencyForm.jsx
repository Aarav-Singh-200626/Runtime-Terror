import React, { useState, useEffect, useRef } from 'react'
import { createRequest } from '../services/api'

const SPECIALTIES = ['', 'cardiology', 'neurology', 'orthopedics', 'general']
const MEDICINES = ['', 'paracetamol', 'antibiotics', 'insulin', 'cardiac_medication']
const URGENCIES = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']
const PROFILES = [
  { id: 'fastest', label: '⚡ Fastest (Speed Limit & Free Flow)' },
  { id: 'safest', label: '🛡️ Safest (Heavy Congestion & Risk Penalty)' },
  { id: 'shortest', label: '📏 Shortest (Pure Distance in KM)' },
]

export default function EmergencyForm({ graph, onCreated }) {
  const villages = (graph?.nodes || []).filter(n => n.type === 'VILLAGE')
  const [form, setForm] = useState({
    village_node: villages[0]?.id || 'village_a',
    specialty_required: 'cardiology',
    urgency: 'CRITICAL',
    medicine_required: 'cardiac_medication',
    profile: 'fastest',
  })
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [executionSteps, setExecutionSteps] = useState([])
  const [isListening, setIsListening] = useState(false)
  const recognitionRef = useRef(null)

  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))

  useEffect(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
    if (SpeechRecognition) {
      const rec = new SpeechRecognition()
      rec.continuous = false
      rec.interimResults = false
      rec.lang = 'en-US'
      rec.onstart = () => setIsListening(true)
      rec.onend = () => setIsListening(false)
      rec.onerror = () => setIsListening(false)
      rec.onresult = (e) => {
        const text = e.results[0][0].transcript.toLowerCase()
        if (text.includes('heart') || text.includes('chest')) {
          setForm(f => ({ ...f, specialty_required: 'cardiology', medicine_required: 'cardiac_medication', urgency: 'CRITICAL' }))
        } else if (text.includes('bone') || text.includes('fracture')) {
          setForm(f => ({ ...f, specialty_required: 'orthopedics', urgency: 'HIGH' }))
        } else if (text.includes('stroke') || text.includes('seizure')) {
          setForm(f => ({ ...f, specialty_required: 'neurology', urgency: 'CRITICAL' }))
        }
      }
      recognitionRef.current = rec
    }
  }, [])

  const toggleListen = () => {
    if (!recognitionRef.current) {
      alert('Speech recognition is not available in this browser.')
      return
    }
    if (isListening) recognitionRef.current.stop()
    else {
      try { recognitionRef.current.start() } catch (e) { recognitionRef.current.stop() }
    }
  }

  const submit = async () => {
    setBusy(true)
    setResult(null)
    setExecutionSteps([
      { step: 1, label: 'Analyzing symptom severity & mapping constraints...', status: 'RUNNING' }
    ])

    try {
      const payload = {
        village_node: form.village_node,
        urgency: form.urgency,
        specialty_required: form.specialty_required || null,
        medicine_required: form.medicine_required || null,
        profile: form.profile,
      }
      const res = await createRequest(payload)

      // Step-by-step progressive animation
      if (res.step_trace && res.step_trace.length > 0) {
        for (let i = 0; i < res.step_trace.length; i++) {
          await new Promise(r => setTimeout(r, 200))
          setExecutionSteps(res.step_trace.slice(0, i + 1))
        }
      }

      setResult(res)
      onCreated && onCreated(res)
    } finally {
      setBusy(false)
    }
  }

  const topHospitals = result?.decision?.top_candidates || []
  const rejectedHospitals = result?.decision?.rejected_candidates || []

  return (
    <div className="grid grid-2" style={{ gap: 16 }}>
      {/* Emergency Input Form */}
      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
          <h3 style={{ margin: 0 }}>Create Emergency Intake Request</h3>
          <button
            className={`btn secondary ${isListening ? 'danger' : ''}`}
            onClick={toggleListen}
            style={{ padding: '4px 10px', fontSize: 12 }}
            title="Dictate symptoms by voice"
          >
            {isListening ? '⏹️ Listening…' : '🎙️ Voice Dictate'}
          </button>
        </div>

        <label>Patient Village / Incident Location</label>
        <select value={form.village_node} onChange={e => set('village_node', e.target.value)}>
          {villages.map(v => <option value={v.id} key={v.id}>{v.name}</option>)}
        </select>

        <div className="grid grid-2" style={{ gap: 10, marginTop: 4 }}>
          <div>
            <label>Urgency Level</label>
            <select value={form.urgency} onChange={e => set('urgency', e.target.value)}>
              {URGENCIES.map(u => <option key={u} value={u}>{u}</option>)}
            </select>
          </div>
          <div>
            <label>Route Weight Profile</label>
            <select value={form.profile} onChange={e => set('profile', e.target.value)}>
              {PROFILES.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
            </select>
          </div>
        </div>

        <div className="grid grid-2" style={{ gap: 10, marginTop: 4 }}>
          <div>
            <label>Specialist Required (Optional)</label>
            <select value={form.specialty_required} onChange={e => set('specialty_required', e.target.value)}>
              {SPECIALTIES.map(s => <option key={s} value={s}>{s || 'None'}</option>)}
            </select>
          </div>
          <div>
            <label>Medicine Required (Optional)</label>
            <select value={form.medicine_required} onChange={e => set('medicine_required', e.target.value)}>
              {MEDICINES.map(m => <option key={m} value={m}>{m || 'None'}</option>)}
            </select>
          </div>
        </div>

        <div style={{ marginTop: 18 }}>
          <button className="btn" onClick={submit} disabled={busy} style={{ width: '100%', padding: '10px 16px', fontSize: 14 }}>
            {busy ? '⚡ Running Routing & Capacity Allocation…' : '🚀 Dispatch Emergency Request'}
          </button>
        </div>

        {/* Live Step-by-Step Execution Loader */}
        {executionSteps.length > 0 && (
          <div style={{ marginTop: 16, background: '#101729', border: '1px solid #232c42', borderRadius: 8, padding: 10 }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: '#8b93a7', textTransform: 'uppercase', marginBottom: 6 }}>
              Algorithmic Execution Pipeline
            </div>
            {executionSteps.map((st, i) => (
              <div key={i} style={{ display: 'flex', alignItems: 'flex-start', gap: 6, padding: '4px 0', fontSize: 12 }}>
                <span style={{ color: st.status === 'FAILED' ? '#ff6b6b' : '#66ffcc' }}>
                  {st.status === 'FAILED' ? '✕' : '✓'}
                </span>
                <div>
                  <span style={{ fontWeight: 600 }}>{st.label}</span>
                  {st.detail && <div className="small" style={{ color: '#8b93a7' }}>{st.detail}</div>}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Multi-Hospital Comparison & Dispatch Confirmation Card */}
      <div className="card">
        <h3>Multi-Hospital Constraint Evaluation &amp; Dispatch Output</h3>

        {result ? (
          <div>
            {/* ER Pre-Alert Transmitted Status Pill */}
            {result.assigned_hospital && (
              <div style={{ background: 'rgba(102, 255, 204, 0.12)', border: '1px solid #66ffcc', borderRadius: 20, padding: '5px 12px', display: 'inline-flex', alignItems: 'center', gap: 6, marginBottom: 12, fontSize: 12, color: '#66ffcc', fontWeight: 600 }}>
                <span>🟢</span> ER Pre-Alert Transmitted to {result.assigned_hospital} (Patient Vitals &amp; ETA Shared)
              </div>
            )}

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
              <div><strong>Request {result.id}</strong> — Status: <span className={`badge ${result.status}`}>{result.status}</span></div>
              <div className="small" style={{ color: '#8b93a7' }}>SLA Target: {result.sla_minutes} min</div>
            </div>

            {result.assigned_hospital ? (
              <div style={{ background: '#101729', padding: 10, borderRadius: 6, marginBottom: 14 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <div>
                    <span className="small">Selected Facility:</span> <strong>{result.assigned_hospital}</strong>
                  </div>
                  <div>
                    <span className="small">Ambulance:</span> <strong style={{ color: '#66a3ff' }}>{result.assigned_ambulance}</strong>
                  </div>
                  <div>
                    <span className="small">Total ETA:</span> <strong style={{ color: '#66ffcc' }}>{result.eta_minutes?.toFixed(1)} min</strong>
                  </div>
                </div>
              </div>
            ) : (
              <div style={{ background: '#291b10', padding: 10, borderRadius: 6, color: '#ff9d6b', marginBottom: 14 }}>
                {result.notes || 'Emergency Queued: Resources currently constrained.'}
              </div>
            )}

            {/* Multi-Hospital Comparison Cards */}
            <div style={{ marginTop: 10 }}>
              <div className="small" style={{ fontWeight: 700, color: '#8b93a7', textTransform: 'uppercase', marginBottom: 6 }}>
                Top Scored Facilities ({topHospitals.length} Feasible Options)
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 12 }}>
                {topHospitals.map((h, i) => (
                  <div key={h.facility_id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: i === 0 ? '#182442' : '#101729', border: i === 0 ? '1px solid #4d7cfe' : '1px solid #1e283d', borderRadius: 6, padding: '8px 10px', fontSize: 12 }}>
                    <div>
                      <strong>{i === 0 ? '🏆 1st (Selected): ' : `${i + 1}th: `}{h.name}</strong>
                      <div className="small" style={{ color: '#8b93a7' }}>
                        Travel: {h.travel_time_min}m · Wait: {h.waiting_time_min}m · Free Beds: {h.beds_available}
                      </div>
                    </div>
                    <div style={{ textAlign: 'right' }}>
                      <div style={{ fontWeight: 700, color: i === 0 ? '#66ffcc' : '#ccd4e6' }}>Score: {h.score}</div>
                      <span className="badge AVAILABLE" style={{ fontSize: 10 }}>Feasible</span>
                    </div>
                  </div>
                ))}
              </div>

              {/* Rejected Hospitals with Constraint Badges */}
              {rejectedHospitals.length > 0 && (
                <div>
                  <div className="small" style={{ fontWeight: 700, color: '#8b93a7', textTransform: 'uppercase', marginBottom: 6 }}>
                    Filtered Out Facilities ({rejectedHospitals.length} Non-Feasible)
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                    {rejectedHospitals.map(r => (
                      <div key={r.facility_id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: '#141722', border: '1px solid #231b22', borderRadius: 6, padding: '6px 10px', fontSize: 12 }}>
                        <div>
                          <span style={{ color: '#9da7bc' }}>{r.name}</span>
                          <div className="small" style={{ color: '#ff6b6b' }}>{r.reason}</div>
                        </div>
                        <span className="badge CLOSED" style={{ fontSize: 10 }}>{r.reason_code || 'REJECTED'}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        ) : (
          <div style={{ textAlign: 'center', padding: '40px 10px', color: '#66738c' }}>
            <div style={{ fontSize: 32, marginBottom: 8 }}>🏥</div>
            <div>Submit an emergency form to view candidate scoring, constraint filtering, and ER pre-alert transmission.</div>
          </div>
        )}
      </div>
    </div>
  )
}
