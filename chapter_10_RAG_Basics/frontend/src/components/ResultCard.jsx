import { Highlight } from './Highlight.jsx'

const num = (value, digits) => (Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : '—')

export default function ResultCard({ result, idPrefix = 'result', active = false, compact = false }) {
  const score = Number(result.score)
  const pct = Number.isFinite(score) ? Math.max(0, Math.min(1, score)) * 100 : 0
  const terms = result.matchedTerms ?? []
  const body = result.text ?? result.preview ?? ''

  return (
    <article
      id={`${idPrefix}-${result.rank}`}
      className={`result-card${active ? ' is-active' : ''}${compact ? ' compact' : ''}`}
    >
      <header className="result-head">
        <span className="rank-badge" title={`rank ${result.rank}`}>
          {result.rank}
        </span>
        <span className="score-pct">{pct.toFixed(1)}%</span>
        <div className="bar" role="img" aria-label={`similarity ${pct.toFixed(1)} percent`}>
          <div className="bar-fill" style={{ width: `${pct}%` }} />
        </div>
        <span className="mono small">score {num(score, 4)}</span>
        <span className="mono small muted">distance {num(result.distance, 4)}</span>
      </header>

      <div className="result-meta">
        <span className="chip tiny">page {result.page}</span>
        <span className="chip tiny">{result.chars} chars</span>
        <span className="mono muted small">{result.id}</span>
      </div>

      {terms.length > 0 ? (
        <div className="term-row">
          <span className="muted tiny-label">keyword overlap:</span>
          {terms.map((term) => (
            <span className="chip tiny term" key={term}>
              {term}
            </span>
          ))}
        </div>
      ) : (
        <div className="term-row muted small">no literal keyword overlap with the question</div>
      )}

      <p className="result-text">
        <Highlight text={body} terms={terms} />
      </p>
    </article>
  )
}
