function timeAgo(epochSeconds) {
  if (!epochSeconds) return '—'
  const seconds = Math.max(0, Date.now() / 1000 - epochSeconds)
  if (seconds < 60) return `${Math.round(seconds)}s ago`
  if (seconds < 3600) return `${Math.round(seconds / 60)}m ago`
  if (seconds < 86400) return `${Math.round(seconds / 3600)}h ago`
  return `${Math.round(seconds / 86400)}d ago`
}

export default function Sidebar({ sources, stats, health, ingest, onIngest, onRefresh }) {
  const phase1 = sources.filter((source) => source.phase === 1)
  const phase2 = sources.filter((source) => source.phase === 2)

  return (
    <aside className="column side">
      <section className="card">
        <div className="card-head">
          <h2>Knowledge base</h2>
          <button type="button" className="ghost" onClick={onRefresh}>
            refresh
          </button>
        </div>
        <ul className="source-list">
          {phase1.map((source) => (
            <li key={source.key} className={source.exists ? '' : 'missing'}>
              <span className="source-label">{source.label}</span>
              <span className="source-folder">{source.folder}</span>
              <span className="source-count">
                {!source.exists ? 'missing' : source.chunks > 0 ? `${source.chunks} chunks` : 'not indexed'}
              </span>
            </li>
          ))}
        </ul>
        <p className="hint">
          {phase2.length > 0 && `${phase2.length} source group is planned for Phase 2. `}
          Chunk counts come from the vector store, so they reflect what is actually searchable.
        </p>
      </section>

      <section className="card">
        <div className="card-head">
          <h2>Ingestion</h2>
          <button type="button" className="primary small" onClick={onIngest} disabled={ingest?.running}>
            {ingest?.running ? 'running…' : 're-index now'}
          </button>
        </div>
        <p className="hint">
          Incremental by content hash: only files whose bytes changed are re-embedded. This is the
          same call the hourly scheduler makes.
        </p>
        {health?.scheduler?.enabled && (
          <p className="hint">
            <strong>Auto-ingest</strong> every {health.scheduler.intervalMinutes} min — next in{' '}
            {Math.max(0, Math.round((health.scheduler.secondsUntilNextRun || 0) / 60))} min
            {health.scheduler.lastRunAt
              ? `, last ran ${timeAgo(health.scheduler.lastRunAt)}`
              : ''}
            {health.scheduler.history?.length > 0 &&
              ` (${health.scheduler.history.filter((run) => run.outcome !== 'started').length} skipped)`}
          </p>
        )}
        {ingest && (
          <>
            <div className={`ingest-state ${ingest.error ? 'bad' : ingest.running ? 'busy' : 'ok'}`}>
              {ingest.error
                ? `failed: ${ingest.error}`
                : ingest.running
                  ? `running for ${ingest.elapsedSeconds}s`
                  : ingest.result
                    ? `done — ${ingest.result.chunksIndexed} chunks in ${ingest.result.durationMs} ms`
                    : 'idle'}
            </div>
            {ingest.lines?.length > 0 && (
              <pre className="log">{ingest.lines.slice(-12).join('\n')}</pre>
            )}
          </>
        )}
      </section>

      {stats?.runs?.length > 0 && (
        <section className="card">
          <div className="card-head">
            <h2>Recent runs</h2>
          </div>
          <ul className="plain-list">
            {stats.runs.map((run) => (
              <li key={run.id}>
                <span>{run.mode}</span>
                <span>
                  {run.files_indexed} files · {run.chunks} chunks
                </span>
                <span className="muted">{timeAgo(run.started_at)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {stats?.recentQueries?.length > 0 && (
        <section className="card">
          <div className="card-head">
            <h2>Recent questions</h2>
          </div>
          <ul className="plain-list">
            {stats.recentQueries.map((query, index) => (
              <li key={index} title={query.question}>
                <span className="truncate">{query.question}</span>
                <span className="muted">
                  {query.hit_count} hits · {query.latency_ms} ms
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {health && (
        <section className="card">
          <div className="card-head">
            <h2>Pipeline</h2>
          </div>
          <ul className="plain-list tight">
            <li>
              <span>Dense</span>
              <span>{health.retrieval.denseTopK} candidates</span>
            </li>
            <li>
              <span>Lexical (BM25)</span>
              <span>{health.retrieval.sparseTopK} candidates</span>
            </li>
            <li>
              <span>Fusion</span>
              <span>RRF k={health.retrieval.rrfK}</span>
            </li>
            <li>
              <span>Rerank pool</span>
              <span>{health.retrieval.rerankTopN}</span>
            </li>
            <li>
              <span>Final context</span>
              <span>
                {health.retrieval.finalK} chunks · max {health.retrieval.maxChunksPerSource}/source
              </span>
            </li>
            <li>
              <span>Vector store</span>
              <span>
                Qdrant ({health.qdrantMode}) · {health.collection}
              </span>
            </li>
          </ul>
        </section>
      )}
    </aside>
  )
}
