import { Fragment } from 'react'

// Dependency-free renderer for the small markdown subset the agent emits
// (headings, bold/italic/inline code, fences, lists, tables, blockquotes).
const INLINE = /(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\*[^*\n]+\*)/g

function inline(text, hint) {
  const out = []
  let last = 0
  let n = 0
  let match
  INLINE.lastIndex = 0
  while ((match = INLINE.exec(text)) !== null) {
    if (match.index > last) out.push(text.slice(last, match.index))
    const token = match[0]
    const key = `${hint}-${n++}`
    if (token.startsWith('**') || token.startsWith('__')) out.push(<strong key={key}>{token.slice(2, -2)}</strong>)
    else if (token.startsWith('`')) out.push(<code key={key}>{token.slice(1, -1)}</code>)
    else out.push(<em key={key}>{token.slice(1, -1)}</em>)
    last = match.index + token.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

const isTableRow = (line) => /^\s*\|.*\|\s*$/.test(line)
const isTableSep = (line) => /^\s*\|[\s:|-]+\|\s*$/.test(line)
const isBullet = (line) => /^\s*[-*+]\s+/.test(line)
const isNumbered = (line) => /^\s*\d+[.)]\s+/.test(line)
const isHeading = (line) => /^#{1,6}\s+/.test(line)
const isQuote = (line) => /^\s*>\s?/.test(line)
const isFence = (line) => /^\s*```/.test(line)

const cells = (line) =>
  line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => cell.trim())

export default function Markdown({ text = '' }) {
  const lines = String(text).replace(/\r\n?/g, '\n').split('\n')
  const blocks = []
  let i = 0
  let key = 0

  while (i < lines.length) {
    const line = lines[i]

    if (isFence(line)) {
      const body = []
      i += 1
      while (i < lines.length && !isFence(lines[i])) body.push(lines[i++])
      i += 1
      blocks.push(<pre key={key++}><code>{body.join('\n')}</code></pre>)
      continue
    }

    if (isHeading(line)) {
      const level = line.match(/^#{1,6}/)[0].length
      const Heading = `h${Math.min(level + 1, 6)}`
      blocks.push(<Heading key={key++}>{inline(line.replace(/^#{1,6}\s+/, ''), `h${key}`)}</Heading>)
      i += 1
      continue
    }

    if (isTableRow(line) && isTableSep(lines[i + 1] || '')) {
      const head = cells(line)
      i += 2
      const rows = []
      while (i < lines.length && isTableRow(lines[i])) rows.push(cells(lines[i++]))
      blocks.push(
        <div className="table-wrap" key={key++}>
          <table>
            <thead>
              <tr>{head.map((cell, c) => <th key={c}>{inline(cell, `th${c}`)}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((row, r) => (
                <tr key={r}>{row.map((cell, c) => <td key={c}>{inline(cell, `td${r}-${c}`)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }

    if (isBullet(line) || isNumbered(line)) {
      const ordered = isNumbered(line)
      const marker = ordered ? /^\s*\d+[.)]\s+/ : /^\s*[-*+]\s+/
      const items = []
      while (i < lines.length && marker.test(lines[i])) items.push(lines[i++].replace(marker, ''))
      const List = ordered ? 'ol' : 'ul'
      blocks.push(
        <List key={key++}>
          {items.map((item, n) => <li key={n}>{inline(item, `li${key}-${n}`)}</li>)}
        </List>,
      )
      continue
    }

    if (isQuote(line)) {
      const body = []
      while (i < lines.length && isQuote(lines[i])) body.push(lines[i++].replace(/^\s*>\s?/, ''))
      blocks.push(<blockquote key={key++}>{inline(body.join(' '), `q${key}`)}</blockquote>)
      continue
    }

    if (!line.trim()) {
      i += 1
      continue
    }

    const body = []
    while (
      i < lines.length &&
      lines[i].trim() &&
      !isFence(lines[i]) &&
      !isHeading(lines[i]) &&
      !isBullet(lines[i]) &&
      !isNumbered(lines[i]) &&
      !isQuote(lines[i]) &&
      !isTableRow(lines[i])
    ) {
      body.push(lines[i++])
    }
    blocks.push(<p key={key++}>{inline(body.join(' '), `p${key}`)}</p>)
  }

  return <>{blocks.map((block, n) => <Fragment key={n}>{block}</Fragment>)}</>
}
