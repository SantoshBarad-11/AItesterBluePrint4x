const TOKEN = /(\*\*[^*]+\*\*|\[S\d+\])/g

/** Split a line into plain text, **bold** runs and [Sn] citation pills. */
function tokenize(text) {
  const tokens = []
  let cursor = 0
  let match
  TOKEN.lastIndex = 0
  while ((match = TOKEN.exec(text)) !== null) {
    if (match.index > cursor) tokens.push({ type: 'text', value: text.slice(cursor, match.index) })
    const value = match[0]
    if (value.startsWith('**')) tokens.push({ type: 'bold', value: value.slice(2, -2) })
    else tokens.push({ type: 'cite', value })
    cursor = match.index + value.length
  }
  if (cursor < text.length) tokens.push({ type: 'text', value: text.slice(cursor) })
  return tokens
}

function RichLine({ text }) {
  return tokenize(text).map((token, index) => {
    if (token.type === 'bold') return <strong key={index}>{token.value}</strong>
    if (token.type === 'cite') return <span key={index} className="cite-pill">{token.value}</span>
    return <span key={index}>{token.value}</span>
  })
}

function Body({ text }) {
  const lines = text.split('\n')
  const blocks = []
  let bullets = []

  const flush = () => {
    if (bullets.length) {
      blocks.push(
        <ul key={`list-${blocks.length}`}>
          {bullets.map((item, index) => (
            <li key={index}>
              <RichLine text={item} />
            </li>
          ))}
        </ul>,
      )
      bullets = []
    }
  }

  lines.forEach((line, index) => {
    const trimmed = line.trim()
    if (!trimmed) {
      flush()
      return
    }
    if (/^[-*•]\s+/.test(trimmed)) {
      bullets.push(trimmed.replace(/^[-*•]\s+/, ''))
      return
    }
    flush()
    if (/^#{1,6}\s+/.test(trimmed)) {
      blocks.push(
        <h4 key={`head-${index}`}>
          <RichLine text={trimmed.replace(/^#{1,6}\s+/, '')} />
        </h4>,
      )
      return
    }
    blocks.push(
      <p key={`p-${index}`}>
        <RichLine text={trimmed} />
      </p>,
    )
  })
  flush()
  return <>{blocks}</>
}

const MODE_LABEL = {
  llm: 'generated answer',
  'retrieval-only': 'retrieval only — no generation model',
  'no-context': 'nothing found',
}

export default function Answer({ result }) {
  const citations = result.citations || []
  return (
    <article className="card answer">
      <div className="card-head">
        <h2>Answer</h2>
        <div className="meta">
          <span className={`mode ${result.mode}`}>{MODE_LABEL[result.mode] || result.mode}</span>
          {result.cached && <span className="mode cached">cached</span>}
          <span className="meta-item">{result.latencyMs} ms</span>
          {result.usage?.totalTokens && <span className="meta-item">{result.usage.totalTokens} tokens</span>}
        </div>
      </div>
      <div className="answer-body">
        <Body text={result.answer || ''} />
      </div>

      {citations.length > 0 && (
        <div className="citations">
          <h3>Sources used</h3>
          <ol>
            {citations.map((citation) => (
              <li key={citation.label}>
                <span className="cite-pill">{`[${citation.label}]`}</span>
                <div>
                  <div className="citation-ref">{citation.reference}</div>
                  <div className="citation-snippet">{citation.snippet}</div>
                </div>
              </li>
            ))}
          </ol>
        </div>
      )}
    </article>
  )
}
