import { useCallback, useEffect, useRef, useState } from 'react'
import { getHealth, runTriage } from './lib/api.js'
import Markdown from './lib/markdown.jsx'

const SAMPLE_KEYS = ['KAN-14']
const INTRO = { id: 'intro', role: 'bot', kind: 'intro' }

let seq = 0
const nextId = () => `m${++seq}`
const seconds = (ms) => `${(ms / 1000).toFixed(1)}s`

function StatusChip({ health }) {
  if (!health) return <span className="chip status">Checking Langflow…</span>
  return health.langflow ? (
    <span className="chip status ok" title={health.langflowUrl}>
      Langflow connected
    </span>
  ) : (
    <span className="chip status down" title={health.langflowUrl}>
      Langflow offline
    </span>
  )
}

function BotResult({ message, onCopy, copied }) {
  return (
    <>
      <div className="meta">
        <a href={message.issueUrl} target="_blank" rel="noreferrer">
          {message.issueKey}
        </a>
        <span className="muted">{seconds(message.durationMs)}</span>
        <button type="button" className="ghost small" onClick={() => onCopy(message.id, message.text)}>
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
      {message.text ? (
        <div className="prose">
          <Markdown text={message.text} />
        </div>
      ) : (
        <p className="warn">The flow finished but returned no message text.</p>
      )}
      <details className="raw">
        <summary>Raw response · request</summary>
        <pre>
          <code>{`${message.request.method} ${message.request.url}\n\n${JSON.stringify(message.raw, null, 2)}`}</code>
        </pre>
      </details>
    </>
  )
}

function Message({ message, onCopy, copiedId, onPick }) {
  if (message.role === 'user') {
    return (
      <div className="row user">
        <div className="bubble">{message.text}</div>
      </div>
    )
  }

  return (
    <div className="row bot">
      <span className="avatar">🐞</span>
      <div className="bubble">
        {message.kind === 'intro' && (
          <>
            <p>
              Hi 👋 Give me a Jira issue key and I&apos;ll run the Bug Triage flow — fetch the issue from Jira,
              analyse it, and post the triage report back here.
            </p>
            <div className="samples">
              {SAMPLE_KEYS.map((key) => (
                <button key={key} type="button" className="chip action" onClick={() => onPick(key)}>
                  Try {key}
                </button>
              ))}
            </div>
          </>
        )}
        {message.kind === 'result' && (
          <BotResult message={message} onCopy={onCopy} copied={copiedId === message.id} />
        )}
        {message.kind === 'error' && (
          <p className="error">
            <strong>Couldn&apos;t run the triage.</strong> {message.text}
          </p>
        )}
      </div>
    </div>
  )
}

export default function App() {
  const [messages, setMessages] = useState([INTRO])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [health, setHealth] = useState(null)
  const [copiedId, setCopiedId] = useState('')
  const chatRef = useRef(null)
  const inputRef = useRef(null)

  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch(() => setHealth({ langflow: false, jiraConfigured: false }))
  }, [])

  useEffect(() => {
    const el = chatRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [messages, busy])

  const submit = useCallback(
    async (preset) => {
      if (busy) return
      const text = (preset ?? input).trim()
      if (!text) return

      setInput('')
      setMessages((prev) => [...prev, { id: nextId(), role: 'user', text }])
      setBusy(true)
      try {
        const result = await runTriage(text)
        setMessages((prev) => [...prev, { id: nextId(), role: 'bot', kind: 'result', ...result }])
      } catch (err) {
        setMessages((prev) => [...prev, { id: nextId(), role: 'bot', kind: 'error', text: err.message }])
      } finally {
        setBusy(false)
        inputRef.current?.focus()
      }
    },
    [busy, input],
  )

  const copy = useCallback(async (id, text) => {
    try {
      await navigator.clipboard.writeText(text || '')
      setCopiedId(id)
      setTimeout(() => setCopiedId(''), 1500)
    } catch {
      /* clipboard unavailable — ignore */
    }
  }, [])

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo">🐞</span>
          <div>
            <h1>Bug Triage Agent</h1>
            <p className="sub">Jira → Langflow → DeepSeek</p>
          </div>
        </div>
        <div className="actions">
          <StatusChip health={health} />
          <button
            type="button"
            className="ghost"
            onClick={() => setMessages([INTRO])}
            disabled={busy}
          >
            Clear chat
          </button>
        </div>
      </header>

      {health && !health.jiraConfigured && (
        <p className="notice">
          Jira credentials missing — add <code>JIRA_EMAIL</code> and <code>JIRA_API_TOKEN</code> to{' '}
          <code>.env</code>, then restart the dev server.
        </p>
      )}

      <main className="chat" ref={chatRef}>
        {messages.map((message) => (
          <Message
            key={message.id}
            message={message}
            onCopy={copy}
            copiedId={copiedId}
            onPick={submit}
          />
        ))}
        {busy && (
          <div className="row bot">
            <span className="avatar">🐞</span>
            <div className="bubble typing">
              <span className="dot" />
              <span className="dot" />
              <span className="dot" />
              <em>Running triage…</em>
            </div>
          </div>
        )}
      </main>

      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault()
          submit()
        }}
      >
        <input
          ref={inputRef}
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Type a Jira issue key, e.g. KAN-14"
          disabled={busy}
          autoFocus
        />
        <button type="submit" className="run" disabled={busy || !input.trim()}>
          {busy ? 'Running…' : '▶ Run'}
        </button>
      </form>
    </div>
  )
}
