import { useCallback, useEffect, useRef, useState } from 'react'
import './App.css'
import { askQuestion, getChunks, getHealth, ingestPdf, searchChunks } from './api.js'
import AskPanel from './components/AskPanel.jsx'
import ChunkExplorer from './components/ChunkExplorer.jsx'
import HowItWorks from './components/HowItWorks.jsx'
import SearchPanel from './components/SearchPanel.jsx'
import StatusBar from './components/StatusBar.jsx'

const DEFAULT_META = { total: 0, chunkSize: 800, chunkOverlap: 120 }

export default function App() {
  const [health, setHealth] = useState(null)
  const [healthLoading, setHealthLoading] = useState(true)
  const [healthError, setHealthError] = useState(null)

  const [chunks, setChunks] = useState([])
  const [chunkMeta, setChunkMeta] = useState(DEFAULT_META)
  const [chunksLoading, setChunksLoading] = useState(false)
  const [chunksError, setChunksError] = useState(null)
  const [ingestStats, setIngestStats] = useState(null)

  const [ingesting, setIngesting] = useState(false)
  const [ingestResult, setIngestResult] = useState(null)
  const [ingestError, setIngestError] = useState(null)

  const [query, setQuery] = useState('')
  const [topK, setTopK] = useState(3)

  const [search, setSearch] = useState({ loading: false, error: null, data: null })
  const [ask, setAsk] = useState({ loading: false, error: null, data: null })
  const [activeCitation, setActiveCitation] = useState({ rank: null, seq: 0 })

  const searchSeq = useRef(0)
  const askSeq = useRef(0)

  const loadHealth = useCallback(async () => {
    setHealthLoading(true)
    setHealthError(null)
    try {
      const data = await getHealth()
      setHealth(data)
      setChunkMeta((meta) => ({
        ...meta,
        chunkSize: data.chunkSize ?? meta.chunkSize,
        chunkOverlap: data.chunkOverlap ?? meta.chunkOverlap,
        total: data.chunkCount ?? meta.total,
      }))
    } catch (err) {
      setHealthError(err.message)
    } finally {
      setHealthLoading(false)
    }
  }, [])

  const loadChunks = useCallback(async () => {
    setChunksLoading(true)
    setChunksError(null)
    try {
      const data = await getChunks({ limit: 500 })
      setChunks(data.chunks ?? [])
      setChunkMeta({
        total: data.total ?? data.chunks?.length ?? 0,
        chunkSize: data.chunkSize ?? DEFAULT_META.chunkSize,
        chunkOverlap: data.chunkOverlap ?? DEFAULT_META.chunkOverlap,
      })
    } catch (err) {
      setChunksError(err.message)
    } finally {
      setChunksLoading(false)
    }
  }, [])

  useEffect(() => {
    loadHealth()
    loadChunks()
  }, [loadHealth, loadChunks])

  const runIngest = useCallback(async () => {
    setIngesting(true)
    setIngestError(null)
    try {
      const data = await ingestPdf()
      setChunks(data.chunks ?? [])
      setIngestStats(data.stats ?? null)
      setChunkMeta({
        total: data.stats?.chunkCount ?? data.chunks?.length ?? 0,
        chunkSize: data.stats?.chunkSize ?? DEFAULT_META.chunkSize,
        chunkOverlap: data.stats?.chunkOverlap ?? DEFAULT_META.chunkOverlap,
      })
      setIngestResult({
        durationMs: data.durationMs,
        pageCount: data.pageCount,
        chunkCount: data.stats?.chunkCount ?? data.chunks?.length ?? 0,
        at: new Date().toLocaleTimeString(),
      })
      setChunksError(null)
      loadHealth()
    } catch (err) {
      setIngestError(err.message)
    } finally {
      setIngesting(false)
    }
  }, [loadHealth])

  const runSearch = useCallback(
    async (overrideQuery) => {
      const q = (typeof overrideQuery === 'string' ? overrideQuery : query).trim()
      if (!q) return
      const seq = ++searchSeq.current
      setSearch({ loading: true, error: null, data: null })
      try {
        const data = await searchChunks(q, topK)
        if (seq === searchSeq.current) setSearch({ loading: false, error: null, data })
      } catch (err) {
        if (seq === searchSeq.current) setSearch({ loading: false, error: err.message, data: null })
      }
    },
    [query, topK],
  )

  const runAsk = useCallback(async () => {
    const q = query.trim()
    if (!q) return
    const seq = ++askSeq.current
    setActiveCitation({ rank: null, seq: 0 })
    setAsk({ loading: true, error: null, data: null })
    try {
      const data = await askQuestion(q, topK)
      if (seq === askSeq.current) setAsk({ loading: false, error: null, data })
    } catch (err) {
      if (seq === askSeq.current) setAsk({ loading: false, error: err.message, data: null })
    }
  }, [query, topK])

  const focusCitation = useCallback((rank) => {
    // bumping seq remounts the target card so its highlight animation replays on every click
    setActiveCitation((prev) => ({ rank, seq: (prev?.seq ?? 0) + 1 }))
    const target = `citation-${rank}`
    const jump = (behavior) => {
      const el = document.getElementById(target)
      if (el) el.scrollIntoView({ behavior, block: 'center' })
    }
    jump('smooth')
    // reduced-motion settings or throttled animation frames can leave the page where it was
    window.setTimeout(() => {
      const el = document.getElementById(target)
      if (!el) return
      const { top, bottom } = el.getBoundingClientRect()
      if (top < 0 || bottom > window.innerHeight) jump('auto')
    }, 450)
  }, [])

  const derivedPageCount = chunks.reduce((max, chunk) => {
    const page = Number(chunk.page)
    return Number.isFinite(page) && page > max ? page : max
  }, 0)

  return (
    <div className="app">
      <StatusBar
        health={health}
        healthLoading={healthLoading}
        healthError={healthError}
        ingesting={ingesting}
        ingestResult={ingestResult}
        ingestError={ingestError}
        derivedPageCount={derivedPageCount || null}
        onIngest={runIngest}
        onReloadHealth={loadHealth}
      />

      <main className="stack">
        <ChunkExplorer
          chunks={chunks}
          chunkSize={chunkMeta.chunkSize}
          chunkOverlap={chunkMeta.chunkOverlap}
          total={chunkMeta.total}
          stats={ingestStats ?? health}
          loading={chunksLoading || ingesting}
          error={chunksError}
          onReload={loadChunks}
        />

        <SearchPanel
          query={query}
          setQuery={setQuery}
          topK={topK}
          setTopK={setTopK}
          onSearch={runSearch}
          loading={search.loading}
          error={search.error}
          data={search.data}
        />

        <AskPanel
          query={query}
          topK={topK}
          onAsk={runAsk}
          loading={ask.loading}
          error={ask.error}
          data={ask.data}
          llmReady={health?.llmReady}
          activeCitation={activeCitation}
          onCitationClick={focusCitation}
        />

        <HowItWorks health={health} />

        <footer className="footer muted small">
          Backend owns extraction, chunking, embeddings and scoring — this UI only visualises what
          it returns. Search never calls the LLM; only <code>POST /api/ask</code> does.
          {ingestResult ? (
            <>
              {' '}
              Last ingest: {ingestResult.chunkCount} chunks in {ingestResult.durationMs} ms (
              {ingestResult.at}).
            </>
          ) : null}
        </footer>
      </main>
    </div>
  )
}
