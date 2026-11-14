import AnswerText from './AnswerText.jsx'
import ResultCard from './ResultCard.jsx'
import Spinner from './Spinner.jsx'

export default function AskPanel({
  query,
  topK,
  onAsk,
  loading,
  error,
  data,
  llmReady,
  activeCitation,
  onCitationClick,
}) {
  const used = new Set((data?.usedCitations ?? []).map(Number))
  const activeRank = activeCitation?.rank ?? null
  const pulseSeq = activeCitation?.seq ?? 0
  const cited = (data?.citations ?? []).filter((c) => (used.size === 0 ? true : used.has(Number(c.rank))))
  const canAsk = query.trim().length > 0 && !loading && llmReady !== false

  return (
    <section className="panel" id="ask">
      <header className="panel-head">
        <div>
          <h2>4 · Ask (retrieve-then-generate)</h2>
          <p className="muted small">
            Same question and same Top K as the search panel above. The retrieved chunks are pasted
            into the prompt, and the model is told to answer only from them and cite them as [n].
          </p>
        </div>
      </header>

      <div className="ask-row">
        <div className="query-preview" title={query}>
          <span className="muted tiny-label">question</span>
          <span>{query.trim() ? query : 'type a question in the search panel above'}</span>
        </div>
        <span className="chip tiny">
          topK <b>{topK}</b>
        </span>
        <button type="button" className="btn primary" onClick={() => onAsk()} disabled={!canAsk}>
          {loading ? <Spinner label="generating…" /> : 'Ask the LLM'}
        </button>
      </div>

      {llmReady === false ? (
        <div className="alert warn">
          <b>LLM key missing.</b> The answer step is unavailable, but the search panel above still
          shows the exact chunks the model would have received.
        </div>
      ) : null}

      {error ? <div className="alert error">{error}</div> : null}

      {data ? (
        <>
          <div className="stat-row">
            <span className="chip">
              model <b>{data.model ?? '—'}</b>
            </span>
            <span className="chip">
              provider <b>{data.provider ?? '—'}</b>
            </span>
            <span className="chip ok">
              took <b>{data.tookMs} ms</b>
            </span>
            <span className="chip">
              prompt tokens <b>{data.usage?.promptTokens ?? '—'}</b>
            </span>
            <span className="chip">
              completion tokens <b>{data.usage?.completionTokens ?? '—'}</b>
            </span>
            <span className="chip">
              total tokens <b>{data.usage?.totalTokens ?? '—'}</b>
            </span>
          </div>

          <div className="answer-wrap">
            <div className="answer-label muted tiny-label">
              answer — the superscript numbers jump to the chunk that supports that sentence
            </div>
            <AnswerText
              answer={data.answer}
              citations={data.citations}
              activeRank={activeRank}
              onCitationClick={onCitationClick}
            />
          </div>

          <h3 className="subhead">
            Cited chunks ({cited.length} of {data.citations?.length ?? 0})
          </h3>
          <div className="result-list">
            {cited.map((citation) => (
              <ResultCard
                key={`cite-${citation.rank}-${citation.id}-${
                  activeRank === Number(citation.rank) ? pulseSeq : 0
                }`}
                result={citation}
                idPrefix="citation"
                active={activeRank === Number(citation.rank)}
                compact
              />
            ))}
          </div>

          {data.results?.length ? (
            <details className="raw-details">
              <summary className="muted small">
                Show all {data.results.length} retrieved chunks sent to the model
              </summary>
              <div className="result-list">
                {data.results.map((result) => (
                  <ResultCard
                    key={`all-${result.rank}-${result.id}`}
                    result={result}
                    idPrefix="raw"
                    compact
                  />
                ))}
              </div>
            </details>
          ) : null}
        </>
      ) : !loading ? (
        <div className="alert info">
          Only this step leaves your machine: the retrieved chunks are sent to the configured LLM
          provider.
        </div>
      ) : null}
    </section>
  )
}
