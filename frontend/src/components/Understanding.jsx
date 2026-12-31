import { useState, useEffect } from 'react'
import { Tags, RefreshCw } from 'lucide-react'
import { Action } from './UI'
import {
  getUnderstanding,
  saveCategory,
  retryUnderstanding,
  documentError,
} from '../api/documents'
import { useWorkspace } from '../features/workspace'
import { useAuth } from '../features/auth'

const groups = {
  Person: 'People',
  Organization: 'Organizations',
  Location: 'Locations',
  Date: 'Dates',
  Money: 'Monetary values',
  Email: 'Email addresses',
  Phone: 'Phone numbers',
  Keyword: 'Keywords',
}

export default function Understanding({ id, onPage, isPdf }) {
  const { notify } = useWorkspace()
  const { refresh } = useAuth()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [busy, setBusy] = useState(false)
  const [choice, setChoice] = useState('')
  const [limit, setLimit] = useState(10)
  useEffect(() => {
    const controller = new AbortController()
    let timer
    async function load() {
      try {
        const result = await getUnderstanding(id, controller.signal)
        if (controller.signal.aborted) return
        setData(result)
        setChoice(result.override || '')
        if (!['completed', 'failed'].includes(result.status))
          timer = setTimeout(load, 3000)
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
  }, [id, revision, refresh])
  async function update(retry) {
    setBusy(true)
    try {
      if (retry) {
        await retryUnderstanding(id)
        setData(null)
        setRevision((v) => v + 1)
      } else {
        await saveCategory(id, choice || null)
        setData({ ...data, override: choice || null })
        notify(choice ? 'Category saved' : 'Prediction restored')
      }
    } catch (e) {
      if (e.response?.status === 401) refresh()
      notify(
        e.response?.status === 409
          ? 'Analysis status changed. Refresh this document.'
          : documentError(e),
        true,
      )
    } finally {
      setBusy(false)
    }
  }
  const pending = !data || !['completed', 'failed'].includes(data.status)
  return (
    <section className="panel flow understanding">
      <h2 className="row">
        <Tags />
        Document insights
      </h2>
      {error ? (
        <>
          <p role="alert">{error}</p>
          <Action
            onClick={() => {
              setError('')
              setRevision((v) => v + 1)
            }}
          >
            Refresh insights
          </Action>
        </>
      ) : pending ? (
        <p role="status">Classifying document and finding entities…</p>
      ) : data.status === 'failed' ? (
        <>
          <p role="alert">
            Analysis failed. Your extracted text is still available.
          </p>
          <Action icon={RefreshCw} disabled={busy} onClick={() => update(true)}>
            Retry analysis
          </Action>
        </>
      ) : (
        <>
          <div className="insight-grid">
            <div>
              <small>
                {data.override ? 'Corrected category' : 'Document category'}
              </small>
              <h3>{data.override || data.category}</h3>
              {data.override && <p>Model decision · {data.category}</p>}
            </div>
            <div>
              <small>Classification confidence</small>
              <h3>
                {data.confidence == null
                  ? 'Unavailable'
                  : (100 * data.confidence).toFixed(1) + '%'}
              </h3>
              <small>{data.model_version || 'Classifier not installed'}</small>
            </div>
          </div>
          {data.category === 'Needs Review' && !data.override && (
            <p>Choose a category below to review this document.</p>
          )}
          <div className="row flex-wrap">
            <select
              aria-label="Correct category"
              value={choice}
              onChange={(e) => setChoice(e.target.value)}
              disabled={busy}
            >
              <option value="">Use model decision</option>
              {data.categories.map((label) => (
                <option key={label}>{label}</option>
              ))}
            </select>
            <Action
              secondary
              onClick={() => update(false)}
              disabled={busy || choice === (data.override || '')}
            >
              {busy ? 'Saving…' : 'Save category'}
            </Action>
          </div>
          <div className="insight-grid">
            {Object.entries(groups).map(([label, title]) => {
              const items = data.entities.filter((item) => item.label === label)
              if (!items.length) return null
              return (
                <div key={label}>
                  <h3>
                    {title} · {items.length}
                  </h3>
                  <div className="entity-list">
                    {items.slice(0, limit).map((item) => (
                      <button
                        type="button"
                        key={item.page + '-' + item.start}
                        onClick={() => onPage(item.page)}
                      >
                        {item.text}
                        <small>{isPdf ? 'p. ' + item.page : 'Source'}</small>
                      </button>
                    ))}
                    {items.length > limit && (
                      <button onClick={() => setLimit((n) => n + 20)}>
                        Show more
                      </button>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
          {!data.entities.length && <p>No entities or keywords detected.</p>}
          <small>
            Open a term to view its source page. Category corrections apply only
            to this document.
          </small>
        </>
      )}
    </section>
  )
}
