import { useEffect, useState } from 'react'
import { Outlet } from 'react-router-dom'
import { listDocuments, documentError } from '../api/documents'

import { Workspace, useWorkspace } from '../features/workspace'
import { useAuth } from '../features/auth'
import { Action } from './UI'

export default function DocumentTools() {
  const workspace = useWorkspace()
  const { user, refresh } = useAuth()
  const [state, setState] = useState(null)
  const [retry, setRetry] = useState(0)
  const id = user?.id
  useEffect(() => {
    if (!id) return
    const controller = new AbortController()
    const signal = controller.signal
    let timer
    async function load() {
      const docs = []
      let page = 1,
        total,
        skipped = 0,
        pending = 0
      do {
        const data = await listDocuments(
          { page: page++, page_size: 100 },
          signal,
        )
        total = data.total
        for (const doc of data.items) {
          if (signal.aborted) return
          if (doc.status === 'failed') skipped++
          else if (doc.status !== 'ready') pending++
          docs.push(doc)
        }
        if (!data.items.length) break
      } while (docs.length < total)
      if (!signal.aborted) {
        setState({ docs, skipped, pending })
        if (pending) timer = setTimeout(poll, 3000)
      }
    }
    function poll() {
      load().catch((error) => {
        if (signal.aborted) return
        if (error.response?.status === 401) refresh()
        setState({ error: documentError(error) })
      })
    }
    poll()
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [id, retry, refresh])
  if (id && !state)
    return (
      <main className="panel" role="status">
        Loading document list…
      </main>
    )
  if (state?.error)
    return (
      <main className="panel flow">
        <p role="alert">{state.error}</p>
        <Action
          onClick={() => {
            setState(null)
            setRetry((n) => n + 1)
          }}
        >
          Retry
        </Action>
      </main>
    )
  return (
    <Workspace.Provider value={{ ...workspace, docs: state?.docs || [] }}>
      {state?.pending > 0 && (
        <p role="status">
          Extracting text from {state.pending} file(s). Results update
          automatically.
        </p>
      )}
      {state?.skipped > 0 && (
        <p role="alert">
          Text unavailable for {state.skipped} files. Check extraction status in
          My documents.
        </p>
      )}
      <Outlet />
    </Workspace.Provider>
  )
}
