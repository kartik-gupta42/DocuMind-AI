import { useState, useEffect } from 'react'
import { Database, RefreshCw } from 'lucide-react'
import { Action } from './UI'
import { indexStatus, reprocessIndex, documentError } from '../api/documents'
import { useAuth } from '../features/auth'
import { useWorkspace } from '../features/workspace'

const labels = {
  waiting: 'Waiting for analysis',
  pending: 'Queued',
  running: 'Generating embeddings',
  completed: 'Ready',
  failed: 'Failed',
  outdated: 'Outdated',
}

export default function EmbeddingStatus({ id }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [revision, setRevision] = useState(0)
  const { refresh } = useAuth()
  const { notify } = useWorkspace()
  useEffect(() => {
    const controller = new AbortController()
    let timer
    async function load() {
      try {
        const state = await indexStatus(id, controller.signal)
        if (controller.signal.aborted) return
        setData(state)
        if (['waiting', 'pending', 'running'].includes(state.status))
          timer = setTimeout(load, 5000)
      } catch (e) {
        if (controller.signal.aborted) return
        if (e.response?.status === 401) refresh()
        setError(documentError(e))
      }
    }
    load()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [id, refresh, revision])
  async function run() {
    setBusy(true)
    try {
      const next = await reprocessIndex(id)
      setData(next)
      notify(
        next.status === 'completed'
          ? 'Index is current. Existing vectors retained.'
          : 'Index queued',
      )
      setRevision((n) => n + 1)
    } catch (e) {
      if (e.response?.status === 401) refresh()
      setError(
        e.response?.status === 409
          ? 'Complete document analysis first.'
          : documentError(e),
      )
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="panel flow index-panel">
      <div className="row justify-between flex-wrap">
        <h2 className="row">
          <Database />
          Vector index
        </h2>
        {data && (
          <span
            role="status"
            className={
              'status ' + (data.status === 'completed' ? 'ready' : data.status)
            }
          >
            {labels[data.status]}
          </span>
        )}
      </div>
      {error ? (
        <>
          <p role="alert">{error}</p>
          <Action
            secondary
            onClick={() => {
              setError('')
              setRevision((n) => n + 1)
            }}
          >
            Refresh index
          </Action>
        </>
      ) : !data ? (
        <p role="status">Checking index…</p>
      ) : (
        <>
          <div className="index-metrics">
            {[
              ['Extracted pages', data.page_count],
              ['Chunks', data.chunk_count],
              ['Current vectors', data.vector_count],
              ['Dimensions', data.dimensions],
            ].map(([name, n]) => (
              <div key={name}>
                <small>{name}</small>
                <h3>{n}</h3>
              </div>
            ))}
          </div>
          <div>
            <strong>{data.model}</strong>
            <p>
              Revision{' '}
              <code title={data.revision}>{data.revision.slice(0, 12)}</code>
            </p>
          </div>
          {data.status === 'failed' && (
            <p role="alert">
              {data.error_code === 'model_unavailable'
                ? 'The local embedding model is missing or invalid. Install the pinned model and retry.'
                : 'Embedding generation failed. Your extracted text is safe.'}
            </p>
          )}
          {data.status === 'completed' && data.chunk_count === 0 && (
            <p>No nonempty text was available to index.</p>
          )}
          {data.status === 'outdated' && (
            <p>
              Source text, index settings or stored vectors have changed.
              Reprocess to update this document.
            </p>
          )}
          <Action
            disabled={
              busy || ['waiting', 'running', 'pending'].includes(data.status)
            }
            secondary
            icon={RefreshCw}
            onClick={run}
          >
            {busy
              ? 'Checking…'
              : data.status === 'failed'
                ? 'Retry embeddings'
                : 'Reprocess index'}
          </Action>
        </>
      )}
    </section>
  )
}
