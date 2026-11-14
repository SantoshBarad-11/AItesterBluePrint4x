import Spinner from './Spinner.jsx'

export default function StatusBar({
  health,
  healthLoading,
  healthError,
  ingesting,
  ingestResult,
  ingestError,
  derivedPageCount,
  onIngest,
  onReloadHealth,
}) {
  // /api/health has no pageCount; fall back to the highest page number seen in the chunks.
  const pageCount = ingestResult?.pageCount ?? health?.pageCount ?? derivedPageCount
  const llmLabel = health?.provider
    ? `${health.provider} · ${health.model ?? 'default model'}`
    : 'unknown'

  return (
    <header className="topbar">
      <div className="topbar-main">
        <div className="brand">
          <span className="brand-dot" />
          <div>
            <h1>RAG Basics Explorer</h1>
            <p className="muted small">
              Follow one confidential PRD from PDF → chunks → embeddings → top-K → LLM answer.
            </p>
          </div>
        </div>

        <div className="topbar-actions">
          <button type="button" className="btn primary" onClick={onIngest} disabled={ingesting}>
            {ingesting ? <Spinner label="ingesting…" /> : '⟳ Re-ingest PDF'}
          </button>
          <button type="button" className="btn ghost" onClick={onReloadHealth} disabled={healthLoading}>
            {healthLoading ? <Spinner /> : '↻'} Status
          </button>
        </div>
      </div>

      {healthError ? (
        <div className="alert error">
          <b>Backend unreachable.</b> {healthError}
        </div>
      ) : null}

      {ingestError ? (
        <div className="alert error">
          <b>Ingest failed.</b> {ingestError}
        </div>
      ) : null}

      {health && health.llmReady === false ? (
        <div className="alert warn">
          <b>LLM key missing.</b> Answers are disabled ({health.provider ?? 'provider'} has no API
          key configured) — search, scores and chunk inspection still work.
        </div>
      ) : null}

      <div className="stat-row">
        <span className="chip doc-chip" title={health?.pdfName ?? 'unknown document'}>
          📄 <b>{health?.pdfName ?? 'connecting…'}</b>
        </span>
        <span className="chip" title={health?.pageCount ? 'reported by the API' : 'derived from the highest chunk page number'}>
          pages <b>{pageCount ?? '—'}</b>
        </span>
        <span className="chip">
          chunks <b>{health?.chunkCount ?? '—'}</b>
        </span>
        <span className="chip">
          collection <b>{health?.collectionName ?? '—'}</b>
        </span>
        <span className="chip">
          embedding <b>{health?.embedding ?? '—'}</b>
        </span>
        <span className="chip">
          LLM <b>{llmLabel}</b>
        </span>
        <span className={`chip ${health?.llmReady ? 'ok' : 'warn-chip'}`}>
          llmReady <b>{String(health?.llmReady ?? false)}</b>
        </span>
        {ingestResult ? (
          <span className="chip ok">
            last ingest <b>{ingestResult.durationMs} ms</b>
          </span>
        ) : null}
      </div>
    </header>
  )
}
