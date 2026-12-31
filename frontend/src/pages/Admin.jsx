import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { useAuth } from '../features/auth'
import { Action, Title } from '../components/UI'

export default function Admin() {
  const { user } = useAuth()
  const [offset, page] = useState(0)
  const [rows, set] = useState(null)
  const [error, warn] = useState('')
  const [rev, refresh] = useState(0)
  useEffect(() => {
    const ctrl = new AbortController()
    api
      .get('/admin/users', { params: { offset }, signal: ctrl.signal })
      .then((r) => {
        set(r.data)
        warn('')
      })
      .catch((e) => {
        if (!ctrl.signal.aborted)
          warn(
            e.response?.status === 403
              ? 'Administrator access required.'
              : 'Unable to load accounts.',
          )
      })
    return () => ctrl.abort()
  }, [offset, rev])
  async function toggle(u) {
    if (!window.confirm((u.active ? 'Suspend ' : 'Enable ') + u.email + '?'))
      return
    try {
      await api.patch(
        '/admin/users/' + u.id,
        { active: !u.active },
        { headers: { 'X-DocuMind-CSRF': '1' } },
      )
      refresh((x) => x + 1)
    } catch {
      warn('Unable to change access.')
    }
  }
  return (
    <main className="flow">
      <Title
        title="Account administration"
        intro="Suspending access signs out existing sessions. Files are preserved."
      />
      {error ? (
        <section className="panel">
          <p role="alert">{error}</p>
          <Action onClick={() => refresh((x) => x + 1)}>Retry</Action>
        </section>
      ) : !rows ? (
        <p role="status">Loading accounts…</p>
      ) : (
        <section className="panel flow">
          {rows.slice(0, 50).map((u) => (
            <div key={u.id} className="row justify-between flex-wrap">
              <div>
                <strong>{u.name}</strong>
                <p>{u.email}</p>
              </div>
              {u.id !== user.id && (
                <Action secondary onClick={() => toggle(u)}>
                  {u.active ? 'Suspend' : 'Enable'}
                </Action>
              )}
            </div>
          ))}
          <div className="row">
            {offset > 0 && (
              <Action onClick={() => page(offset - 50)}>Previous</Action>
            )}
            {rows.length > 50 && (
              <Action onClick={() => page(offset + 50)}>Next</Action>
            )}
          </div>
        </section>
      )}
    </main>
  )
}
