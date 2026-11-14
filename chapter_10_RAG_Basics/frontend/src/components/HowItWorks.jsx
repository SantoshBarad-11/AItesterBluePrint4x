export default function HowItWorks({ health }) {
  return (
    <details className="panel collapsible" id="how">
      <summary>
        <h2>5 · How this works</h2>
        <span className="muted small">the whole pipeline in five steps</span>
      </summary>

      <ol className="steps">
        <li>
          <b>Extract.</b> The PRD is parsed page by page (<code>pypdf</code>) and whitespace is
          normalised, so every character still knows which page it came from.
        </li>
        <li>
          <b>Chunk.</b> A {health?.chunkSize ?? 800}-character window slides through the text in
          steps of {(health?.chunkSize ?? 800) - (health?.chunkOverlap ?? 120)} characters, carrying{" "}
          {health?.chunkOverlap ?? 120} characters of overlap. Each cut snaps back to the nearest
          sentence/paragraph boundary so chunks never start mid-word.
        </li>
        <li>
          <b>Embed.</b> Every chunk (and later every question) is turned into a vector by{" "}
          <code>{health?.embedding ?? 'all-MiniLM-L6-v2 (ONNX)'}</code>. Embedding runs locally —
          nothing leaves this machine.
        </li>
        <li>
          <b>Similarity + top-K.</b> The question vector is compared to every stored chunk vector
          with <b>cosine similarity</b>. ChromaDB returns a cosine <i>distance</i> (0 = identical
          direction, 2 = opposite), and the API reports{' '}
          <code>score = 1 - cosine distance</code> as a 0–1 similarity, higher = closer. The K
          chunks with the best score are kept ({health?.topK ?? 3} by default). A high score only
          means “points the same way”, not “answers the question” — which is why the raw chunk text
          is shown next to it.
        </li>
        <li>
          <b>Answer.</b> Only in this last step are the top-K chunks plus the question sent to the
          LLM (<code>{health?.model ?? 'deepseek-chat'}</code>), with instructions to answer from
          those chunks alone and cite them as <code>[1]</code>, <code>[2]</code>, … Every citation in
          the answer maps back to a rank on this page, so you can audit the claim.
        </li>
      </ol>

      <p className="muted small">
        Retrieval quality is decided in steps 2–4. Too-large chunks dilute the signal; too-small
        chunks lose context; too little overlap hides requirements that straddle a boundary.
      </p>
    </details>
  )
}
