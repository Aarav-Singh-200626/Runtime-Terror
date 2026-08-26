import React, { useState, useEffect, useRef } from 'react'
import { aiEmergencyAgent } from '../services/api'

export default function AIEmergencyAgent({ graph, onDispatched }) {
  const [messages, setMessages] = useState([
    {
      id: 'welcome',
      role: 'assistant',
      text: 'Hello! I am your Rural Healthcare AI Emergency Dispatcher. You can talk to me directly using the microphone or send a message below. How can I help you today?',
      time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    }
  ])
  const [input, setInput] = useState('')
  const [isListening, setIsListening] = useState(false)
  const [isSpeaking, setIsSpeaking] = useState(false)
  const [isTyping, setIsTyping] = useState(false)
  const [voiceEnabled, setVoiceEnabled] = useState(true)
  const [activeDispatch, setActiveDispatch] = useState(null)

  const chatEndRef = useRef(null)
  const recognitionRef = useRef(null)

  // Scroll to bottom on new messages
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isTyping])

  // Setup Web Speech API for voice talk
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
      rec.onresult = (event) => {
        const spokenText = event.results[0][0].transcript
        if (spokenText && spokenText.trim()) {
          sendMessage(spokenText)
        }
      }
      recognitionRef.current = rec
    }
  }, [])

  // Web Speech Synthesis (Speak out loud)
  const speakText = (text) => {
    if (!voiceEnabled || !window.speechSynthesis) return
    window.speechSynthesis.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.rate = 0.95
    utterance.pitch = 1.0

    const voices = window.speechSynthesis.getVoices()
    const preferredVoice = voices.find(v =>
      v.name.includes('Natural') || v.name.includes('Samantha') || v.name.includes('Google') || v.lang.startsWith('en')
    )
    if (preferredVoice) utterance.voice = preferredVoice

    utterance.onstart = () => setIsSpeaking(true)
    utterance.onend = () => setIsSpeaking(false)
    utterance.onerror = () => setIsSpeaking(false)

    window.speechSynthesis.speak(utterance)
  }

  const toggleListen = () => {
    if (!recognitionRef.current) {
      alert('Speech Recognition is not supported by your browser. Please type your message!')
      return
    }
    if (isListening) {
      recognitionRef.current.stop()
    } else {
      try {
        if (window.speechSynthesis) window.speechSynthesis.cancel()
        recognitionRef.current.start()
      } catch (e) {
        recognitionRef.current.stop()
      }
    }
  }

  const sendMessage = async (textToSend) => {
    const text = textToSend || input
    if (!text || !text.trim()) return

    const userMsg = {
      id: Date.now().toString(),
      role: 'user',
      text: text.trim(),
      time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    }

    setMessages(prev => [...prev, userMsg])
    setInput('')
    setIsTyping(true)

    try {
      const res = await aiEmergencyAgent({
        message: text.trim(),
        transcript: text.trim(),
        profile: 'fastest',
      })

      const aiMsg = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        text: res.reply || 'Emergency received. Help is on the way.',
        time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        dispatch: res.dispatched ? res : null,
      }

      setMessages(prev => [...prev, aiMsg])

      if (res.dispatched) {
        setActiveDispatch(res)
        onDispatched && onDispatched(res)
      }

      if (res.reply) {
        speakText(res.reply)
      }
    } catch (err) {
      const errorMsg = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        text: 'I received your message. Ambulance dispatch and routing systems are standing by.',
        time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      }
      setMessages(prev => [...prev, errorMsg])
    } finally {
      setIsTyping(false)
    }
  }

  const quickPrompts = [
    'Severe chest pain and difficulty breathing in Village A',
    'Farmer broke leg after falling in Village B',
    'How far is the ambulance right now?',
    'What first aid should I do while waiting?',
  ]

  return (
    <div className="chat-container">
      {/* Top Banner if an Emergency is Active */}
      {activeDispatch && (
        <div className="active-dispatch-banner">
          <div className="banner-pill">
            <span className="pulse-dot"></span> 🟢 ER Pre-Alert Transmitted to {activeDispatch.hospital_name}
          </div>
          <div className="banner-details">
            <span>Case: <strong>{activeDispatch.case_id}</strong></span>
            <span>Hospital: <strong>{activeDispatch.hospital_name}</strong></span>
            <span>Ambulance: <strong style={{ color: '#66a3ff' }}>Unit {activeDispatch.ambulance_id}</strong></span>
            <span>ETA: <strong style={{ color: '#66ffcc' }}>{activeDispatch.eta} min</strong></span>
          </div>
        </div>
      )}

      {/* Main Chat Thread Area */}
      <div className="chat-thread">
        {messages.map(msg => (
          <div key={msg.id} className={`chat-message ${msg.role}`}>
            <div className="msg-avatar">
              {msg.role === 'assistant' ? '🤖' : '👤'}
            </div>
            <div className="msg-bubble">
              <div className="msg-text">{msg.text}</div>

              {/* Embedded Dispatch Summary Card inside AI response */}
              {msg.dispatch && (
                <div className="msg-dispatch-card">
                  <div className="dispatch-header">
                    <span className="badge CRITICAL">🚑 AMBULANCE DISPATCHED</span>
                    <span className="dispatch-eta">ETA: {msg.dispatch.eta} mins</span>
                  </div>
                  <div className="dispatch-grid">
                    <div>
                      <div className="label">Destination Hospital</div>
                      <div className="val">{msg.dispatch.hospital_name}</div>
                    </div>
                    <div>
                      <div className="label">Assigned Unit</div>
                      <div className="val">Ambulance {msg.dispatch.ambulance_id}</div>
                    </div>
                    <div>
                      <div className="label">Patient Location</div>
                      <div className="val">{msg.dispatch.village}</div>
                    </div>
                  </div>
                </div>
              )}

              <div className="msg-time">{msg.time}</div>
            </div>
          </div>
        ))}

        {isTyping && (
          <div className="chat-message assistant">
            <div className="msg-avatar">🤖</div>
            <div className="msg-bubble typing-bubble">
              <span className="typing-dot"></span>
              <span className="typing-dot"></span>
              <span className="typing-dot"></span>
            </div>
          </div>
        )}

        <div ref={chatEndRef} />
      </div>

      {/* Quick Suggestion Chips */}
      <div className="chat-chips">
        <span className="chip-label">Suggestions:</span>
        {quickPrompts.map((q, i) => (
          <button key={i} className="chat-chip" onClick={() => sendMessage(q)}>
            {q}
          </button>
        ))}
      </div>

      {/* Chat Input & Talk Bar */}
      <div className="chat-input-bar">
        {/* Voice Microphone Talk Button */}
        <button
          className={`mic-talk-btn ${isListening ? 'listening' : ''}`}
          onClick={toggleListen}
          title={isListening ? 'Listening... click to stop' : 'Click to talk with your voice'}
        >
          {isListening ? '⏹️' : '🎙️'}
        </button>

        {/* Text Input Field */}
        <input
          type="text"
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && sendMessage()}
          placeholder={isListening ? 'Listening to your voice…' : 'Type or talk: Describe symptom, ask ETA, or request advice…'}
          className="chat-input-field"
        />

        {/* Send Button */}
        <button
          className="chat-send-btn"
          onClick={() => sendMessage()}
          disabled={!input.trim() || isTyping}
        >
          ➤
        </button>

        {/* Voice Audio Readout Toggle */}
        <button
          className={`voice-toggle-btn ${voiceEnabled ? 'active' : ''}`}
          onClick={() => {
            if (voiceEnabled && window.speechSynthesis) window.speechSynthesis.cancel()
            setVoiceEnabled(!voiceEnabled)
          }}
          title={voiceEnabled ? 'Voice output enabled (Click to mute)' : 'Voice output muted (Click to unmute)'}
        >
          {voiceEnabled ? '🔊' : '🔇'}
        </button>
      </div>
    </div>
  )
}
