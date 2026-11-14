const parse = (res, data) => {
  if (!res.ok) throw new Error(data?.error || `Request failed (HTTP ${res.status})`)
  return data
}

export async function getHealth() {
  const res = await fetch('/api/health')
  const data = await res.json().catch(() => ({}))
  return parse(res, data)
}

export async function runTriage(message) {
  const res = await fetch('/api/triage', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message }),
  })
  const data = await res.json().catch(() => ({}))
  return parse(res, data)
}
