const INLINE = /(\*\*[^*\n]+\*\*|\[\d+\])/g

function renderInline(text, keyPrefix, onCitationClick, activeRank, knownRanks) {
  const nodes = []
  const re = new RegExp(INLINE.source, 'g')
  let last = 0
  let match
  let i = 0

  while ((match = re.exec(text)) !== null) {
    if (match.index > last) nodes.push(text.slice(last, match.index))
    const token = match[0]
    if (token.startsWith('**')) {
      nodes.push(<strong key={`${keyPrefix}-b${i}`}>{token.slice(2, -2)}</strong>)
    } else {
      const rank = Number(token.slice(1, -1))
      const known = knownRanks.has(rank)
      nodes.push(
        <button
          type="button"
          key={`${keyPrefix}-c${i}`}
          className={`cite${activeRank === rank ? ' is-active' : ''}${known ? '' : ' unknown'}`}
          title={known ? `Show cited chunk ${rank}` : `Citation ${rank} is not in the retrieved set`}
          onClick={() => onCitationClick?.(rank)}
        >
          {rank}
        </button>,
      )
    }
    last = match.index + token.length
    i += 1
  }

  if (last < text.length) nodes.push(text.slice(last))
  return nodes
}

/**
 * Markdown-ish renderer for model output. Everything is built as React elements —
 * the answer string is never injected as HTML.
 */
export default function AnswerText({ answer, citations = [], activeRank, onCitationClick }) {
  const knownRanks = new Set(citations.map((c) => Number(c.rank)))
  const lines = String(answer ?? '').split(/\r?\n/)
  const blocks = []
  let bullets = null

  const flushBullets = () => {
    if (bullets) {
      blocks.push(<ul key={`ul-${blocks.length}`}>{bullets}</ul>)
      bullets = null
    }
  }

  lines.forEach((line, idx) => {
    const trimmed = line.trim()
    if (!trimmed) {
      flushBullets()
      return
    }

    const bullet = trimmed.match(/^[-*•]\s+(.*)$/)
    if (bullet) {
      bullets = bullets ?? []
      bullets.push(
        <li key={`li-${idx}`}>
          {renderInline(bullet[1], `li${idx}`, onCitationClick, activeRank, knownRanks)}
        </li>,
      )
      return
    }

    flushBullets()

    const heading = trimmed.match(/^#{1,6}\s+(.*)$/)
    if (heading) {
      blocks.push(
        <h4 key={`h-${idx}`}>
          {renderInline(heading[1], `h${idx}`, onCitationClick, activeRank, knownRanks)}
        </h4>,
      )
      return
    }

    blocks.push(
      <p key={`p-${idx}`}>
        {renderInline(trimmed, `p${idx}`, onCitationClick, activeRank, knownRanks)}
      </p>,
    )
  })

  flushBullets()

  return <div className="answer">{blocks}</div>
}
