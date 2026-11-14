function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

/** Case-insensitive substring highlighting built from the backend's matchedTerms list. */
export function Highlight({ text, terms }) {
  const source = String(text ?? '')
  const list = [
    ...new Set(
      (terms ?? [])
        .map((t) => String(t ?? '').trim())
        .filter((t) => t.length > 0),
    ),
  ]
  if (list.length === 0) return source

  const re = new RegExp(`(${list.map(escapeRegExp).join('|')})`, 'gi')
  const lower = list.map((t) => t.toLowerCase())
  const parts = source.split(re)

  return parts.map((part, i) =>
    lower.includes(part.toLowerCase()) ? (
      <mark className="hl" key={i}>
        {part}
      </mark>
    ) : (
      <span key={i}>{part}</span>
    ),
  )
}
