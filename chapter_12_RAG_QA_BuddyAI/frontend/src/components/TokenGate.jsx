import { useState } from 'react'

/**
 * Shown when the API rejects a request with 401.
 *
 * The index holds PRDs, bug history and internal source code, so a deployed
 * QABuddy requires a shared token. The token is kept in localStorage and sent as
 * a bearer header; it is never placed in a URL, where it would end up in logs.
 */
export default function TokenGate({ onSubmit }) {
  const [value, setValue] = useState('')

  return (
    <div className="gate">
      <form
        className="card gate-card"
        onSubmit={(event) => {
          event.preventDefault()
          if (value.trim()) onSubmit(value.trim())
        }}
      >
        <div className="logo">QA</div>
        <h1>QABuddy.ai</h1>
        <p>
          This knowledge base is protected. Enter the access token your administrator configured as{' '}
          <code>QABUDDY_API_TOKEN</code>.
        </p>
        <input
          type="password"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder="access token"
          autoFocus
        />
        <button className="primary" type="submit" disabled={!value.trim()}>
          Unlock
        </button>
      </form>
    </div>
  )
}
