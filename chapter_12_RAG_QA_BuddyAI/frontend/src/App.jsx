import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  apiUnconfigured,
  ask,
  AuthError,
  getHealth,
  getIngestStatus,
  getSources,
  getStats,
  setToken,
  startIngest,
} from './api'
import Answer from './components/Answer'
import Hits from './components/Hits'
import Sidebar from './components/Sidebar'
import TokenGate from './components/TokenGate'
import './styles.css'

const EXAMPLES = [
  'Why is testLoginPositiveVWO flaky and what is the proposed fix?',
  'Which login test cases are not automated yet?',
  'What does the CI pipeline do before the Selenium suite runs?',
  'How does LoginPage wait for the dashboard after login?',
  'Which modules have no test coverage at all?',
  'What was decided about the login health check stage?',
]

export default function App() {
  const [health, setHealth] = useState(null)
  const [sources, setSources] = useState([])
  const [stats, setStats] = useState(null)
  const [question, setQuestion] = useState('')
  const [selected, setSelected] = useState([])
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [needsToken, setNeedsToken] = useState(false)
  const [ingest, setIngest] = useState(null)

  const handleFailure = useCallback((failure) => {
    if (failure instanceof AuthError) {
      setNeedsToken(true)
      return
    }
    setError(
      apiUnconfigured
        ? 'This build has no API configured. Set VITE_API_BASE in the hosting project\'s ' +
            'environment variables to your API origin (for example https://qabuddy-api.example.com) ' +
            'and redeploy.'
        : `Backend unreachable: ${failure.message}`,
    )
  }, [])

  const refresh = useCallback(async () => {
    try {
      const [healthBody, sourcesBody, statsBody] = await Promise.all([getHealth(), getSources(), getStats()])
      setHealth(healthBody)
      setSources(sourcesBody.sources || [])
      setStats(statsBody)
      setNeedsToken(false)
      setError('')
    } catch (failure) {
      handleFailure(failure)
    }
  }, [handleFailure])

  useEffect(() => {
    refresh()
  }, [refresh])

  // Poll only while an ingest run is active, then refresh the knowledge base view.
  useEffect(() => {
    if (!ingest?.running) return undefined
    const timer = setInterval(async () => {
      const status = await getIngestStatus()
      setIngest(status)
      if (!status.running) refresh()
    }, 1500)
    return () => clearInterval(timer)
  }, [ingest?.running, refresh])

  const toggleSource = (sourceType) => {
    setSelected((current) =>
      current.includes(sourceType) ? current.filter((item) => item !== sourceType) : [...current, sourceType],
    )
  }

  const submit = async (event) => {
    event?.preventDefault()
    const trimmed = question.trim()
    if (!trimmed || loading) return
    setLoading(true)
    setError('')
    try {
      setResult(await ask({ question: trimmed, sourceTypes: selected.length ? selected : null }))
      const latest = await getStats()
      setStats(latest)
    } catch (failure) {
      handleFailure(failure)
    } finally {
      setLoading(false)
    }
  }

  const runIngest = async () => {
    try {
      setIngest(await startIngest({ incremental: true }))
      setError('')
    } catch (failure) {
      setError(failure.message)
    }
  }

  const indexedSources = useMemo(() => sources.filter((source) => source.phase === 1), [sources])
  const chunkCount = health?.chunkCount ?? 0

  // Hooks above run unconditionally; the gate is only a different render.
  if (needsToken) {
    return (
      <TokenGate
        onSubmit={(value) => {
          setToken(value)
          refresh()
        }}
      />
    )
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo">QA</span>
          <div>
            <h1>QABuddy.ai</h1>
            <p>Hybrid RAG over your frameworks, test cases, tickets and CI history</p>
          </div>
        </div>
        <div className="badges">
          <Badge label="chunks" value={chunkCount} />
          <Badge label="lexical docs" value={health?.bm25Size ?? 0} />
          <Badge label="embedding" value={health?.embeddingModel ?? '—'} />
          <Badge label="reranker" value={health?.rerankerStatus ?? '—'} />
          <Badge label="generation" value={health?.llm ?? '—'} />
          <Badge
            label="access"
            value={
              health
                ? health.authEnabled
                  ? 'token required'
                  : 'open (no token set)'
                : 'not connected'
            }
          />
        </div>
      </header>

      {!health?.llmReady && health && (
        <div className="notice">
          No generation model is configured, so answers are extractive: the retriever still
          runs end to end and the passages it found are shown with their sources. Add an API key
          (or point <code>OLLAMA_BASE_URL</code> at a local model) in <code>backend/.env</code> to
          get written answers.
        </div>
      )}

      <main className="layout">
        <section className="column main">
          <form className="ask" onSubmit={submit}>
            <textarea
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.shiftKey) submit(event)
              }}
              placeholder="Ask about a failing test, a test case, a PRD section, a ticket or a method…"
              rows={2}
            />
            <div className="ask-actions">
              <div className="filters">
                <span className="filters-label">Search in:</span>
                {indexedSources.map((source) => (
                  <button
                    type="button"
                    key={source.key}
                    className={selected.includes(source.sourceType) ? 'chip on' : 'chip'}
                    onClick={() => toggleSource(source.sourceType)}
                    title={`${source.folder} · ${source.chunks} chunks`}
                  >
                    {source.label}
                    <span className="chip-count">{source.chunks}</span>
                  </button>
                ))}
                {selected.length > 0 && (
                  <button type="button" className="chip clear" onClick={() => setSelected([])}>
                    clear
                  </button>
                )}
              </div>
              <button className="primary" type="submit" disabled={loading || !question.trim()}>
                {loading ? 'Searching…' : 'Ask QABuddy'}
              </button>
            </div>
          </form>

          <div className="examples">
            {EXAMPLES.map((example) => (
              <button
                type="button"
                key={example}
                onClick={() => {
                  setQuestion(example)
                }}
              >
                {example}
              </button>
            ))}
          </div>

          {error && <div className="error">{error}</div>}

          {result && <Answer result={result} />}
          {result?.hits?.length > 0 && <Hits hits={result.hits} debug={result.debug} />}
        </section>

        <Sidebar
          sources={sources}
          stats={stats}
          health={health}
          ingest={ingest}
          onIngest={runIngest}
          onRefresh={refresh}
        />
      </main>
    </div>
  )
}

function Badge({ label, value }) {
  return (
    <div className="badge">
      <span className="badge-label">{label}</span>
      <span className="badge-value">{value}</span>
    </div>
  )
}
