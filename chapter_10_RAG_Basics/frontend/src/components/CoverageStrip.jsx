import { useMemo } from 'react'

const LANE_H = 17
const LANE_GAP = 3

/**
 * Give every chunk a [start, end) character window. `/api/ingest` returns real offsets;
 * `/api/chunks` does not, so fall back to the sliding-window step the backend uses.
 */
export function withOffsets(chunks, chunkSize, chunkOverlap) {
  const size = Number.isFinite(chunkSize) && chunkSize > 0 ? chunkSize : 800
  const overlap = Number.isFinite(chunkOverlap) && chunkOverlap >= 0 ? chunkOverlap : 0
  const step = Math.max(1, size - overlap)

  return chunks.map((chunk, i) => {
    const chars = Number(chunk.chars) || String(chunk.text ?? '').length
    const start = Number.isFinite(chunk.start) ? chunk.start : i * step
    const end = Number.isFinite(chunk.end) ? chunk.end : start + chars
    return { ...chunk, chars, start, end }
  })
}

function assignLanes(blocks) {
  const laneEnds = []
  const lanes = blocks.map((block) => {
    let lane = laneEnds.findIndex((end) => end <= block.start)
    if (lane === -1) {
      lane = laneEnds.length
      laneEnds.push(block.end)
    } else {
      laneEnds[lane] = block.end
    }
    return lane
  })
  return { lanes, laneCount: Math.max(1, laneEnds.length) }
}

function pageHue(page) {
  const p = Number(page) || 1
  return (p * 47) % 360
}

export default function CoverageStrip({ chunks, chunkSize, chunkOverlap, selectedId, onSelect }) {
  const view = useMemo(() => {
    const blocks = withOffsets(chunks, chunkSize, chunkOverlap)
    if (blocks.length === 0) return null
    const docChars = Math.max(...blocks.map((b) => b.end), 1)
    const { lanes, laneCount } = assignLanes(blocks)
    const totalChars = blocks.reduce((sum, b) => sum + b.chars, 0)
    return { blocks, lanes, laneCount, docChars, totalChars }
  }, [chunks, chunkSize, chunkOverlap])

  if (!view) {
    return <p className="muted small">No chunks to visualise yet.</p>
  }

  const { blocks, lanes, laneCount, docChars, totalChars } = view
  const overlapChars = totalChars - docChars
  const overlapPct = docChars > 0 ? (overlapChars / docChars) * 100 : 0

  return (
    <div className="strip-wrap">
      <div className="strip-head">
        <span className="muted small">
          Coverage strip — each block is one chunk, placed at its character offset in the whole
          document. Overlapping blocks are the {overlapChars.toLocaleString()} characters of
          overlap ({overlapPct.toFixed(1)}% duplicated text).
        </span>
      </div>

      <div
        className="strip"
        style={{ height: laneCount * (LANE_H + LANE_GAP) + LANE_GAP }}
        role="list"
        aria-label="Chunk coverage strip"
      >
        {blocks.map((block, i) => {
          const left = (block.start / docChars) * 100
          const width = ((block.end - block.start) / docChars) * 100
          const hue = pageHue(block.page)
          return (
            <button
              type="button"
              role="listitem"
              key={block.id ?? i}
              className={`strip-block${String(block.id) === String(selectedId) ? ' is-selected' : ''}`}
              style={{
                left: `${left}%`,
                width: `max(${width}%, 4px)`,
                top: LANE_GAP + lanes[i] * (LANE_H + LANE_GAP),
                height: LANE_H,
                background: `hsla(${hue}, 62%, 52%, 0.55)`,
                borderColor: `hsla(${hue}, 70%, 68%, 0.85)`,
              }}
              title={`#${block.index} · page ${block.page} · ${block.chars} chars · offset ${block.start}–${block.end}`}
              onClick={() => onSelect?.(block.id)}
            >
              <span className="strip-block-label">{block.index}</span>
            </button>
          )
        })}
      </div>

      <div className="strip-axis">
        <span>0</span>
        <span className="muted small">
          {docChars.toLocaleString()} chars · {blocks.length} chunks · {laneCount} overlapping row
          {laneCount === 1 ? '' : 's'}
        </span>
        <span>{docChars.toLocaleString()}</span>
      </div>
    </div>
  )
}
