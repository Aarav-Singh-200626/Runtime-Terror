import React, { useState, useEffect, useRef } from 'react'
import { aiEmergencyAgent } from '../services/api'

export default function AIEmergencyAgent({ graph, onDispatched }) {
  const [transcript, setTranscript] = useState('Patient has severe chest pain, sweating, and difficulty breathing in Village A.')
  const [isListening, setIsListening] = useState(false)
  const [isSpeaking, setIsSpeaking] = useState(false)
  const [isProcessing, setIsProcessing] = useState(false)
  const [response, setResponse] = useState(null)
  const [executionSteps, setExecutionSteps] = useState([])
  const [currentStepIndex, setCurrentStepIndex] = useState(-1)
  const recognitionRef = useRef(null)

  const samplePrompts = [
    'Patient has severe chest pain, sweating, and difficulty breathing in Village A.',
    'Farmer suffered a serious leg fracture after falling from a tractor in Village B.',
    'Elderly patient having a sudden stroke and loss of consciousness in Village D.',
    'Child with high fever, dehydration, and severe throat infection in Village E.',
  ]

  useEffect(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
    if (SpeechRecognition) {
      const recognition = new SpeechRecognition()
      recognition.continuous = false
      recognition.interimResults = false
      recognition.lang = 'en-US'

      recognition.onstart = () => setIsListening(true)
      recognition.onend = () => setIsListening(false)
      recognition.onerror = () => setIsListening(false)
      recognition.onresult = (event) => {
        const text = event.results[0][0].transcript
        setTranscript(text)
        handleDispatch(text)
      }
      recognitionRef.current = recognition
    }
  }, [])

  const toggleListen = () => {
    if (!recognitionRef.current) {
      alert('Speech Recognition is not supported by your browser. You can type your symptom in the text box!')
      return
    }
    if (isListening) {
      recognitionRef.current.stop()
    } else {
      try {
        recognitionRef.current.start()
      } catch (e) {
        recognitionRef.current.stop()
      }
    }
  }

  const speakText = (text) => {
    if (!window.speechSynthesis) return
    window.speechSynthesis.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.rate = 0.95
    utterance.pitch = 1.05

    // Choose an empathetic natural voice if available
    const voices = window.speechSynthesis.getVoices()
    const preferredVoice = voices.find(v => v.name.includes('Natural') || v.name.includes('Samantha') || v.name.includes('Google') || v.lang === 'en-US')
    if (preferredVoice) utterance.voice = preferredVoice

    utterance.onstart = () => setIsSpeaking(true)
    utterance.onend = () => setIsSpeaking(false)
    utterance.onerror = () => setIsSpeaking(false)

    window.speechSynthesis.speak(utterance)
  }

  const handleDispatch = async (customText) => {
    const textToSubmit = customText || transcript
    if (!textToSubmit.trim()) return

    setIsProcessing(true)
    setResponse(null)
    setExecutionSteps([])
    setCurrentStepIndex(0)

    try {
      // Step 1: progressive visualization
      setExecutionSteps([
        { step: 1, label: 'Analyzing symptom severity & mapping constraints...', status: 'RUNNING', ms: '0.3' }
      ])
      setCurrentStepIndex(1)

      const res = await aiEmergencyAgent({ transcript: textToSubmit, profile: 'fastest' })

      // Animate execution loader steps
      if (res.step_trace && res.step_trace.length > 0) {
        for (let i = 0; i < res.step_trace.length; i++) {
          await new Promise(r => setTimeout(r, 220))
          setExecutionSteps(res.step_trace.slice(0, i + 1))
          setCurrentStepIndex(i + 1)
        }
      }

      setResponse(res)
      if (res.reply) {
        speakText(res.reply)
      }
      onDispatched && onDispatched(res)
    } catch (err) {
      console.error(err)
    } finally {
      setIsProcessing(false)
    }
  }

  return (
    <div className="ai-agent-container grid grid-2">
      {/* Left Column: Voice & Input Controls */}
      <div className="card">
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
          <h3 style={{ margin: 0, color: '#66ffcc' }}>🎙️ Local AI Emergency Voice Agent</h3>
          <span className="badge AVAILABLE" style={{ fontSize: 11 }}>Ollama LLM + Speech API</span>
        </div>

        <p className="small" style={{ color: '#aab1c4', marginBottom: 14 }}>
          Hands-free emergency voice dispatcher with empathetic audio response, constraint-aware hospital allocation, and instant dynamic routing.
        </p>

        {/* Voice Trigger Pulse Area */}
        <div className="voice-mic-hero" style={{ textAlign: 'center', padding: '18px 0', background: '#101626', borderRadius: 8, border: '1px solid #1f2a44', marginBottom: 16 }}>
          <button
            className={`mic-button ${isListening ? 'listening' : ''}`}
            onClick={toggleListen}
            title={isListening ? 'Listening... click to stop' : 'Click to speak emergency condition'}
            style={{
              width: 72, height: 72, borderRadius: '50%', border: 'none',
              background: isListening ? '#e14b4b' : '#4d7cfe', color: '#fff',
              fontSize: 28, cursor: 'pointer', outline: 'none',
              boxShadow: isListening ? '0 0 20px rgba(225, 75, 75, 0.7)' : '0 0 15px rgba(77, 124, 254, 0.4)',
              transition: 'all 0.3s ease'
            }}
          >
            {isListening ? '⏹️' : '🎙️'}
          </button>
          <div style={{ marginTop: 10, fontSize: 13, fontWeight: 600, color: isListening ? '#ff6b6b' : '#8b93a7' }}>
            {isListening ? 'Listening to speech... Speak condition now' : 'Click microphone to speak (or edit text below)'}
          </div>
          {isSpeaking && (
            <div className="small" style={{ color: '#66ffcc', marginTop: 4 }}>
              🔊 AI Dispatcher is speaking response...
            </div>
          )}
        </div>

        <label style={{ fontWeight: 600 }}>Emergency Symptom &amp; Location Transcript</label>
        <textarea
          rows={3}
          value={transcript}
          onChange={e => setTranscript(e.target.value)}
          placeholder="Describe symptoms, patient condition, and village..."
          style={{ width: '100%', background: '#0b0f18', border: '1px solid #2a3350', color: '#e6e9f0', borderRadius: 6, padding: 10, fontSize: 13 }}
        />

        <div style={{ marginTop: 10 }}>
          <div className="small" style={{ marginBottom: 6, color: '#8b93a7' }}>⚡ Quick Scenario Presets:</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {samplePrompts.map((p, idx) => (
              <button
                key={idx}
                className="chip-btn"
                onClick={() => { setTranscript(p); handleDispatch(p) }}
                style={{ background: '#192238', border: '1px solid #283658', color: '#ccd4e6', borderRadius: 14, padding: '4px 10px', fontSize: 11, cursor: 'pointer' }}
              >
                {p.slice(0, 38)}…
              </button>
            ))}
          </div>
        </div>

        <div style={{ marginTop: 16, display: 'flex', gap: 10 }}>
          <button
            className="btn"
            onClick={() => handleDispatch()}
            disabled={isProcessing || !transcript.trim()}
            style={{ flex: 1, padding: '10px 16px', fontSize: 14 }}
          >
            {isProcessing ? '⚡ Computing Optimal Dispatch…' : '🚀 Dispatch Emergency via AI Agent'}
          </button>
          {response && (
            <button
              className="btn secondary"
              onClick={() => speakText(response.reply)}
              title="Replay Voice Dispatch Response"
            >
              🔊 Replay Audio
            </button>
          )}
        </div>
      </div>

      {/* Right Column: Visual Execution Loader & Dynamic Confirmation Card */}
      <div className="card">
        <h3 style={{ color: '#66a3ff' }}>📊 Real-Time Algorithmic Execution &amp; Dispatch Output</h3>

        {/* Live Step-by-Step Execution Loader */}
        <div className="execution-loader-card" style={{ background: '#101626', border: '1px solid #1f2a44', borderRadius: 8, padding: 12, marginBottom: 14 }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: '#8b93a7', marginBottom: 8, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            Visual Proof of Computation
          </div>

          {executionSteps.length === 0 && !isProcessing && (
            <div className="small" style={{ color: '#66738c', fontStyle: 'italic' }}>
              Awaiting emergency trigger. Submit voice or text to observe live step-by-step constraint mapping and A* routing.
            </div>
          )}

          {executionSteps.map((step, idx) => (
            <div key={idx} className="step-row" style={{ display: 'flex', alignItems: 'flex-start', gap: 8, padding: '6px 0', borderBottom: idx < executionSteps.length - 1 ? '1px solid #1a233a' : 'none' }}>
              <span style={{ color: step.status === 'FAILED' ? '#ff6b6b' : '#66ffcc', fontSize: 14 }}>
                {step.status === 'FAILED' ? '❌' : '✓'}
              </span>
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 12, fontWeight: 600, color: '#e6e9f0' }}>
                  {step.label}
                  {step.time_ms && <span style={{ color: '#4d7cfe', marginLeft: 6, fontSize: 11 }}>({step.time_ms} ms)</span>}
                </div>
                {step.detail && <div className="small" style={{ color: '#8b93a7', marginTop: 2 }}>{step.detail}</div>}
              </div>
            </div>
          ))}
        </div>

        {/* Dynamic Dispatch Confirmation Card */}
        {response ? (
          <div className="dispatch-confirm-card" style={{ background: '#141d33', border: '1px solid #2d3c63', borderRadius: 8, padding: 14 }}>
            {/* ER Pre-Alert Pill */}
            <div style={{ background: 'rgba(102, 255, 204, 0.12)', border: '1px solid #66ffcc', borderRadius: 20, padding: '5px 12px', display: 'inline-flex', alignItems: 'center', gap: 6, marginBottom: 12, fontSize: 12, color: '#66ffcc', fontWeight: 600 }}>
              <span>🟢</span> ER Pre-Alert Transmitted to {response.hospital_name} (Patient Vitals &amp; ETA Shared)
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
              <div style={{ fontSize: 15, fontWeight: 700, color: '#fff' }}>
                Case Ref: <span style={{ color: '#4d7cfe' }}>{response.case_id}</span>
              </div>
              <span className={`badge ${response.urgency}`}>{response.urgency}</span>
            </div>

            <div className="grid grid-3" style={{ gap: 8, marginBottom: 12 }}>
              <div style={{ background: '#0e1526', padding: 8, borderRadius: 6 }}>
                <div className="small" style={{ color: '#8b93a7' }}>Assigned Hospital</div>
                <div style={{ fontWeight: 600, fontSize: 13, color: '#ff6b6b' }}>{response.hospital_name}</div>
              </div>
              <div style={{ background: '#0e1526', padding: 8, borderRadius: 6 }}>
                <div className="small" style={{ color: '#8b93a7' }}>Ambulance Allocated</div>
                <div style={{ fontWeight: 600, fontSize: 13, color: '#66a3ff' }}>Unit {response.ambulance_id}</div>
              </div>
              <div style={{ background: '#0e1526', padding: 8, borderRadius: 6 }}>
                <div className="small" style={{ color: '#8b93a7' }}>Estimated Arrival</div>
                <div style={{ fontWeight: 700, fontSize: 14, color: '#66ffcc' }}>{response.eta} min</div>
              </div>
            </div>

            {/* Empathetic Dispatch Speech Text */}
            <div style={{ background: '#0b0f1a', borderRadius: 6, padding: 10, borderLeft: '3px solid #66ffcc' }}>
              <div className="small" style={{ color: '#66ffcc', fontWeight: 600, marginBottom: 4 }}>
                💬 Empathetic Dispatcher Response (Spoken Out Loud):
              </div>
              <div style={{ fontSize: 13, color: '#e6e9f0', fontStyle: 'italic', lineHeight: 1.4 }}>
                "{response.reply}"
              </div>
            </div>
          </div>
        ) : (
          <div style={{ textAlign: 'center', padding: '30px 10px', color: '#66738c' }}>
            <div style={{ fontSize: 32, marginBottom: 8 }}>🚑</div>
            <div>Submit an emergency request above to see dynamic hospital &amp; ambulance assignment with ER pre-alert.</div>
          </div>
        )}
      </div>
    </div>
  )
}
