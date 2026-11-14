import ResultCard from './ResultCard.jsx'
import Spinner from './Spinner.jsx'

const EXAMPLES = [
  'What are the login validation rules?',
  'What are the acceptance criteria?',
  'What user roles are defined?',
  'What error messages must the login screen show?',
]

export default function SearchPanel({
  query,
  setQuery,
  topK,
  setTopK,
  onSearch,
  loading,
  error,
  data,
}) {
  const submit = (event) => {
    event.preventDefault()
    onSearch()
  }

  return (
    <section className="panel" id="search">
      <header className="panel-head">
        <div>
          <h2>3 · Search (vector similarity, no LLM)</h2>
          <p className="muted small">
            Your question is embedded with the same model as the chunks, then ChromaDB returns the
            top-K nearest chunks by cosine similarity.
          </p>
        </div>
      </header>

      <form className="query-row" onSubmit={submit}>
        <input
          id="query-input"
          className="input"
          type="text"
          value={query}
          placeholder="Ask something about the PRD…"
          onChange={(event) => setQuery(event.target.value)}
          aria-label="Search query"
        />

        <label className="topk">
          <span className="muted small">Top K</span>
          <select
            className="select"
            value={topK}
            onChange={(event) => setTopK(Number(event.target.value))}
            aria-label="Number of results"
          >
            {Array.from({ length: 10 }, (_, i) => i + 1).map((k) => (
              <option key={k} value={k}>
                {k}
              </option>
            ))}
          </select>
        </label>

        <button type="submit" className="btn primary" disabled={loading || query.trim().length === 0}>
          {loading ? <Spinner label="searching…" /> : 'Search'}
        </button>
      </form>

      <div className="example-row">
        <span className="muted tiny-label">examples:</span>
        {EXAMPLES.map((example) => (
          <button
            type="button"
            className="example"
            key={example}
            onClick={() => {
              setQuery(example)
              onSearch(example)
            }}
          >
            {example}
          </button>
        ))}
      </div>

      {error ? <div className="alert error">{error}</div> : null}

      {data ? (
        <>
          <div className="stat-row">
            <span className="chip">
              results <b>{data.results?.length ?? 0}</b>
            </span>
            <span className="chip">
              topK <b>{data.topK}</b>
            </span>
            <span className="chip ok">
              took <b>{data.tookMs} ms</b>
            </span>
          </div>

          {data.results?.length ? (
            <div className="result-list">
              {data.results.map((result) => (
                <ResultCard key={`${result.rank}-${result.id}`} result={result} />
              ))}
            </div>
          ) : (
            <div className="alert info">
              No chunks matched <b>{data.query}</b>. Try different wording.
            </div>
          )}
        </>
      ) : !loading ? (
        <div className="alert info">
          Search is vector-only: it never calls the LLM, so it costs nothing and works even without
          an API key.
        </div>
      ) : null}
    </section>
  )
}
