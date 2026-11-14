import { useEffect, useMemo, useRef, useState } from 'react'
import CoverageStrip from './CoverageStrip.jsx'
import Spinner from './Spinner.jsx'

const MAX_RENDERED = 400

export default function ChunkExplorer({
  chunks,
  chunkSize,
  chunkOverlap,
  total,
  stats,
  loading,
  error,
  onReload,
}) {
  const [expandedId, setExpandedId] = useState(null)
  const [focusId, setFocusId] = useState(null)
  const cardRefs = useRef(new Map())

  useEffect(() => {
    if (focusId == null) return
    const el = cardRefs.current.get(String(focusId))
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [focusId])

  const visible = useMemo(() => chunks.slice(0, MAX_RENDERED), [chunks])

  const avgChars = useMemo(() => {
    if (!chunks.length) return 0
    return Math.round(chunks.reduce((sum, c) => sum + (Number(c.chars) || 0), 0) / chunks.length)
  }, [chunks])

  const focusChunk = (id) => {
    setExpandedId((current) => (String(current) === String(id) ? null : id))
    setFocusId(id)
  }

  return (
    <section className="panel" id="chunks">
      <header className="panel-head">
        <div>
          <h2>2 · Chunking visualiser</h2>
          <p className="muted small">
            The PDF is extracted page by page, then a {chunkSize}-character window slides forward{" "}
            {Math.max(1, chunkSize - chunkOverlap)} characters at a time, carrying{" "}
            {chunkOverlap} characters of overlap so a sentence split across a boundary is still
            findable in both chunks.
          </p>
        </div>
        <button type="button" className="btn ghost" onClick={onReload} disabled={loading}>
          {loading ? <Spinner /> : '↻'} Reload chunks
        </button>
      </header>

      {error ? <div className="alert error">{error}</div> : null}

      <div className="stat-row">
        <span className="chip">
          chunkSize <b>{chunkSize}</b>
        </span>
        <span className="chip">
          chunkOverlap <b>{chunkOverlap}</b>
        </span>
        <span className="chip">
          stored chunks <b>{total ?? chunks.length}</b>
        </span>
        <span className="chip">
          avg chars <b>{avgChars}</b>
        </span>
        {stats?.documentChars != null ? (
          <span className="chip">
            document chars <b>{Number(stats.documentChars).toLocaleString()}</b>
          </span>
        ) : null}
        {stats?.avgChunkChars != null ? (
          <span className="chip">
            avg (server) <b>{stats.avgChunkChars}</b>
          </span>
        ) : null}
      </div>

      {chunks.length === 0 ? (
        loading ? (
          <div className="alert info">
            <Spinner /> Loading chunks…
          </div>
        ) : (
          <div className="alert info">
            No chunks yet — press <b>Re-ingest PDF</b> to extract, chunk and embed the document.
          </div>
        )
      ) : (
        <>
          <CoverageStrip
            chunks={chunks}
            chunkSize={chunkSize}
            chunkOverlap={chunkOverlap}
            selectedId={expandedId}
            onSelect={focusChunk}
          />

          <div className="chunk-list">
            {visible.map((chunk) => {
              const isOpen = String(expandedId) === String(chunk.id)
              return (
                <article
                  key={chunk.id}
                  ref={(el) => {
                    if (el) cardRefs.current.set(String(chunk.id), el)
                    else cardRefs.current.delete(String(chunk.id))
                  }}
                  className={`chunk-card${isOpen ? ' is-open' : ''}`}
                >
                  <button
                    type="button"
                    className="chunk-head"
                    onClick={() => focusChunk(chunk.id)}
                    aria-expanded={isOpen}
                  >
                    <span className="chunk-idx">#{chunk.index}</span>
                    <span className="chip tiny">page {chunk.page}</span>
                    <span className="chip tiny">{chunk.chars} chars</span>
                    <span className="mono muted small chunk-id-text">{chunk.id}</span>
                    <span className="grow" />
                    <span className="muted small">{isOpen ? '− collapse' : '+ full text'}</span>
                  </button>
                  <p className={`chunk-text${isOpen ? '' : ' clamped'}`}>
                    {isOpen ? chunk.text : chunk.preview || chunk.text}
                  </p>
                </article>
              )
            })}
          </div>

          {chunks.length > MAX_RENDERED ? (
            <p className="muted small">
              Showing the first {MAX_RENDERED} of {chunks.length} chunks to keep the page responsive.
            </p>
          ) : null}
        </>
      )}
    </section>
  )
}
