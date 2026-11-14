import { useState } from 'react'

const SOURCE_LABEL = {
  jira_ticket: 'JIRA',
  company_doc: 'Docs',
  meeting_note: 'Meeting',
  diagram: 'Diagram',
  prd: 'PRD',
  jenkins_log: 'CI',
  code: 'Code',
  test_case: 'Test case',
  test_case_rollup: 'Module rollup',
}

/** The "show your work" panel: why each chunk was retrieved, and by which arm. */
export default function Hits({ hits, debug }) {
  const [open, setOpen] = useState(null)

  return (
    <section className="card hits">
      <div className="card-head">
        <h2>Retrieved context</h2>
        <div className="meta">
          <span className="meta-item">{hits.length} chunks kept</span>
          {debug && <span className="meta-item">{debug.denseCandidates} dense candidates</span>}
          {debug && <span className="meta-item">{debug.sparseCandidates} lexical candidates</span>}
          {debug && (
            <span className="meta-item">{debug.reranked ? 'reranked' : 'RRF order (reranker off)'}</span>
          )}
        </div>
      </div>

      {debug?.expandedQuery && debug.expandedQuery !== debug.query && (
        <p className="expanded">
          <strong>Query expansion:</strong> {debug.expandedQuery}
        </p>
      )}

      <ul className="hit-list">
        {hits.map((hit, index) => {
          const meta = hit.metadata || {}
          const isOpen = open === hit.id
          return (
            <li key={hit.id} className={isOpen ? 'hit open' : 'hit'}>
              <button type="button" className="hit-head" onClick={() => setOpen(isOpen ? null : hit.id)}>
                <span className="hit-rank">{index + 1}</span>
                <span className={`tag ${meta.source_type || ''}`}>
                  {SOURCE_LABEL[meta.source_type] || meta.source_type}
                </span>
                <span className="hit-title">
                  {meta.ticket_key || meta.test_case_id || meta.symbol || meta.doc_title || meta.doc_id}
                </span>
                <span className="hit-scores">
                  {hit.denseRank && <em title="rank in dense (vector) results">d{hit.denseRank}</em>}
                  {hit.sparseRank && <em title="rank in BM25 results">b{hit.sparseRank}</em>}
                  <em title="reciprocal rank fusion score">rrf {hit.rrfScore?.toFixed(4)}</em>
                  {hit.rerankScore != null && (
                    <em className="rerank" title="cross-encoder score">
                      rerank {hit.rerankScore.toFixed(3)}
                    </em>
                  )}
                </span>
              </button>
              <p className="hit-preview">{isOpen ? hit.text : hit.preview}</p>
              {isOpen && (
                <dl className="hit-meta">
                  {Object.entries(meta)
                    .filter(([, value]) => value !== '' && value !== null && value !== undefined)
                    .map(([key, value]) => (
                      <div key={key}>
                        <dt>{key}</dt>
                        <dd>{String(value)}</dd>
                      </div>
                    ))}
                </dl>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
