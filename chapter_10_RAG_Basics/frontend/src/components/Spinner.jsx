export default function Spinner({ label }) {
  return (
    <span className="spinner" role="status" aria-live="polite">
      <span className="spinner-dot" />
      {label ? <span className="muted small">{label}</span> : null}
    </span>
  )
}
