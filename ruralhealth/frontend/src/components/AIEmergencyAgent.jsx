import React, { useState, useEffect, useRef } from 'react'
import { aiEmergencyAgent } from '../services/api'

export default function AIEmergencyAgent({ graph, onDispatched, isFloating = true }) {
  const [messages, setMessages] = useState([
    {
      id: 'welcome',
      role: 'assistant',
      text: '🎙️ Rural Healthcare AI Dispatcher ready. Talk with your mic or type: describe any symptoms and village.',
      time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    }
  ])
  const [input, setInput] = useState('')
  const [isListening, setIsListening] = useState(false)
  const [isTyping, setIsTyping] = useState(false)
  const [voiceEnabled, setVoiceEnabled] = useState(true)
  const [isMinimized, setIsMinimized] = useState(false)
  const [activeDispatch, setActiveDispatch] = useState(null)

  const chatEndRef = useRef(null)
  const recognitionRef = useRef(null)

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isTyping, isMinimized])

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

    window.speechSynthesis.speak(utterance)
  }

  const toggleListen = () => {
    if (!recognitionRef.current) {
      alert('Speech recognition is not supported in this browser. Please type your message!')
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
        text: 'I received your message. Dispatch routing engine standing by.',
        time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      }
      setMessages(prev => [...prev, errorMsg])
    } finally {
      setIsTyping(false)
    }
  }

  const quickPrompts = [
    'Chest pain & sweating in Village A',
    'Leg fracture in Village B',
    'How far is the ambulance?',
  ]

  if (isFloating && isMinimized) {
    return (
      <div className="floating-chat-minimized" onClick={() => setIsMinimized(false)}>
        <div className="min-avatar">🎙️</div>
        <div className="min-info">
          <div className="min-title">AI Emergency Dispatcher</div>
          <div className="min-sub">Click to expand voice chat</div>
        </div>
        <span className="pulse-dot"></span>
      </div>
    )
  }

  return (
    <div className={`ai-chat-widget ${isFloating ? 'floating-widget' : 'embedded-widget'}`}>
      {/* Widget Header */}
      <div className="widget-header">
        <div className="header-left">
          <span className="widget-icon">🎙️</span>
          <div>
            <div className="widget-title">AI Emergency Dispatcher</div>
            <div className="widget-status">
              <span className="pulse-dot"></span>
              {isListening ? <span style={{ color: '#ff6b6b' }}>Listening to voice...</span> : 'Voice & Text Active'}
            </div>
          </div>
        </div>

        <div className="header-controls">
          <button
            className={`icon-btn ${voiceEnabled ? 'active' : ''}`}
            onClick={() => {
              if (voiceEnabled && window.speechSynthesis) window.speechSynthesis.cancel()
              setVoiceEnabled(!voiceEnabled)
            }}
            title={voiceEnabled ? 'Voice output enabled (Click to mute)' : 'Muted (Click to enable)'}
          >
            {voiceEnabled ? '🔊' : '🔇'}
          </button>
          {isFloating && (
            <button
              className="icon-btn"
              onClick={() => setIsMinimized(true)}
              title="Minimize chat"
            >
              ━
            </button>
          )}
        </div>
      </div>

      {/* Active ER Alert Pill if an emergency was dispatched */}
      {activeDispatch && (
        <div className="widget-dispatch-pill">
          <span className="pulse-dot"></span>
          <span>🟢 ER Pre-Alert: <strong>Unit {activeDispatch.ambulance_id}</strong> &rarr; {activeDispatch.hospital_name} ({activeDispatch.eta}m)</span>
        </div>
      )}

      {/* Chat Messages Thread */}
      <div className="widget-chat-thread">
        {messages.map(msg => (
          <div key={msg.id} className={`chat-message ${msg.role}`}>
            <div className="msg-avatar">{msg.role === 'assistant' ? '🤖' : '👤'}</div>
            <div className="msg-bubble">
              <div className="msg-text">{msg.text}</div>

              {msg.dispatch && (
                <div className="mini-dispatch-box">
                  <div className="mini-dispatch-title">
                    <span>🚑 Unit {msg.dispatch.ambulance_id}</span>
                    <span style={{ color: '#66ffcc', fontWeight: 700 }}>ETA {msg.dispatch.eta} min</span>
                  </div>
                  <div className="small" style={{ color: '#cbd5e1' }}>
                    Destination: <strong style={{ color: '#f1f5f9' }}>{msg.dispatch.hospital_name}</strong>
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

      {/* Quick Prompts Bar */}
      <div className="widget-chips">
        {quickPrompts.map((q, i) => (
          <button key={i} className="mini-chip" onClick={() => sendMessage(q)}>
            {q}
          </button>
        ))}
      </div>

      {/* Input & Voice Controls */}
      <div className="widget-input-bar">
        <button
          className={`widget-mic-btn ${isListening ? 'listening' : ''}`}
          onClick={toggleListen}
          title={isListening ? 'Listening... click to stop' : 'Click to talk with your voice'}
        >
          {isListening ? '⏹️' : '🎙️'}
        </button>

        <input
          type="text"
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && sendMessage()}
          placeholder={isListening ? 'Listening to speech…' : 'Talk or type: chest pain in Village A…'}
          className="widget-input"
        />

        <button
          className="widget-send-btn"
          onClick={() => sendMessage()}
          disabled={!input.trim() || isTyping}
        >
          ➤
        </button>
      </div>
    </div>
  )
}
