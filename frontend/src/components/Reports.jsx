import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  BookOpen,
  Download,
  FileStack,
  History,
  RefreshCw,
  Trash2,
} from 'lucide-react'
import { api } from '../api/client'
import { useWorkspace } from '../features/workspace'
import { Action } from './UI'

const headers = { 'X-DocuMind-CSRF': '1' }
const modes = {
  collection: 'Collection',
  short: 'Short',
  detailed: 'Detailed',
  executive: 'Executive',
  sections: 'By section',
  pages: 'By page',
  points: 'Key points',
}
const compareModes = {
  comparison: 'General comparison',
  research: 'Research papers',
}
const labels = { ...modes, ...compareModes }

function Evidence({ items }) {
  if (!items?.length) return <small>No matching passage identified.</small>
  return (
    <ul className="report-evidence">
      {items.map((x, i) => (
        <li key={i}>
          <p>{x.text}</p>
          <Link
            className="textlink"
            to={'/documents/' + x.document_id + '?page=' + x.page_number}
          >
            <BookOpen />
            {x.filename} · Page {x.page_number}
          </Link>
          {x.quote !== x.text && (
            <details>
              <summary>Source passage</summary>
              <blockquote>{x.quote}</blockquote>
            </details>
          )}
        </li>
      ))}
    </ul>
  )
}

function Summary({ doc, mode }) {
  return (
    <section className="panel flow report-body">
      <div className="row justify-between flex-wrap">
        <h2>{doc.name}</h2>
        <small>
          {doc.covered} / {doc.pages} pages covered
        </small>
      </div>
      {doc.warnings.map((w) => (
        <p role="status" key={w}>
          {w}
        </p>
      ))}
      {doc.synthesis.length > 0 && (
        <>
          <h3>AI synthesis</h3>
          <Evidence items={doc.synthesis} />
        </>
      )}
      <h3>Extractive takeaways</h3>
      <Evidence items={doc.overview} />
      {['sections', 'pages', 'detailed'].includes(mode) &&
        doc.sections.map((part, i) => (
          <details key={i} open={mode === 'pages' || mode === 'sections'}>
            <summary>{part.title}</summary>
            <Evidence items={part.items} />
          </details>
        ))}
      <h3>Dates, figures and terminology</h3>
      {!Object.keys(doc.features).length && (
        <small>No matching information identified.</small>
      )}
      {Object.entries(doc.features).map(([label, items]) => (
        <details key={label}>
          <summary>
            {label} · {items.length}
          </summary>
          <Evidence items={items} />
        </details>
      ))}
    </section>
  )
}

function Comparison({ data }) {
  const c = data.comparison
  return (
    <>
      <section className="panel flow report-body">
        <h2>Side-by-side evidence</h2>
        <p>
          Empty cells mean no matching passage was identified. Review the
          sources before interpreting gaps.
        </p>
        <div tabIndex={0} className="matrix">
          <table>
            <thead>
              <tr>
                <th>Topic</th>
                {data.documents.map((d) => (
                  <th key={d.id}>{d.name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {c.matrix.map((r) => (
                <tr key={r.label}>
                  <th scope="row">{r.label}</th>
                  {r.cells.map((cell, i) => (
                    <td key={i}>
                      <Evidence items={cell} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className="panel flow report-body">
        <h2>Potential discrepancies</h2>
        <p>
          Check the surrounding context, effective dates and units before
          treating a difference as a contradiction.
        </p>
        {c.conflicts.length ? (
          c.conflicts.map((pair, i) => <Evidence items={pair} key={i} />)
        ) : (
          <small>No comparable value changes detected.</small>
        )}
        <h2>Shared wording and topics</h2>
        {c.shared.length ? (
          c.shared.map((pair, i) => <Evidence items={pair} key={i} />)
        ) : (
          <small>No clear overlap detected.</small>
        )}
        <h2>Distinct wording</h2>
        {!c.differences.length && <small>No distinct terms identified.</small>}
        {c.differences.map((d, i) => (
          <div key={i}>
            <h3>Compared with {d.against}</h3>
            <Evidence items={d.items} />
          </div>
        ))}
      </section>
    </>
  )
}

export default function Reports({ ids, compare = false }) {
  const { docs, notify } = useWorkspace()
  const [mode, setMode] = useState(compare ? 'comparison' : 'short')
  const [scope, setScope] = useState([])
  const [focus, setFocus] = useState('')
  const [enhance, setEnhance] = useState(false)
  const [history, setHistory] = useState([])
  const [current, setCurrent] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [reload, setReload] = useState(0)
  const timer = useRef()
  const selected = [
    ...ids,
    ...scope.filter(
      (id) => (compare || mode === 'collection') && !ids.includes(id),
    ),
  ]
  const ready =
    (mode !== 'collection' || selected.length > 1) &&
    selected.every((id) =>
      docs.some((d) => d.id === id && d.status === 'ready'),
    )
  const result = current?.result
  useEffect(() => {
    let live = true
    async function load() {
      const rows = []
      for (let offset = 0; live; offset += 50) {
        const { data } = await api.get('/reports', { params: { offset } })
        rows.push(...data.items)
        if (!data.more) break
      }
      if (live)
        setHistory(
          rows.filter(
            (r) =>
              ['research', 'comparison'].includes(r.options.mode) === compare,
          ),
        )
    }
    load().catch(() => {
      if (live) setError('Report history is unavailable.')
    })
    return () => {
      live = false
    }
  }, [reload, compare])
  useEffect(() => () => clearTimeout(timer.current), [])
  function failure(e) {
    setBusy(false)
    setError(
      {
        409: 'Wait for successful text extraction before generating this report.',
        422: 'Choose distinct sources and a focus of up to 32 words.',
        429: 'Too many requests. Try again shortly.',
        404: 'Report or source no longer available.',
      }[e.response?.status] ||
        'Report request failed. Retry or reopen the saved report.',
    )
  }
  async function open(id) {
    clearTimeout(timer.current)
    setError('')
    setBusy(true)
    try {
      const { data } = await api.get('/reports/' + id)
      setCurrent(data)
      if (data.status === 'running') {
        timer.current = setTimeout(() => open(id), 1800)
        return
      }
      setBusy(false)
      setReload((n) => n + 1)
    } catch (e) {
      failure(e)
    }
  }
  async function run(retry = false) {
    setBusy(true)
    setError('')
    setCurrent(null)
    try {
      const body = retry
        ? { ...current.options, retry: true }
        : { document_ids: selected, mode, focus, enhance }
      const { data } = await api.post('/reports', body, {
        headers,
        timeout: 30000,
      })
      notify(data.reused ? 'Opening saved report' : 'Preparing report')
      await open(data.id)
    } catch (e) {
      failure(e)
    }
  }
  async function remove() {
    if (!confirm('Delete this saved report?')) return
    try {
      await api.delete('/reports/' + current.id, { headers })
      setCurrent(null)
      setReload((n) => n + 1)
      notify('Report deleted')
    } catch (e) {
      failure(e)
    }
  }
  return (
    <>
      <section className="panel flow report-config">
        <div className="row justify-between flex-wrap">
          <h2>{compare ? 'Comparison report' : 'Document summary'}</h2>
          <label className="row">
            <History />
            <select
              aria-label="Report history"
              disabled={busy}
              value={current?.id || ''}
              onChange={(e) =>
                e.target.value ? open(e.target.value) : setCurrent(null)
              }
            >
              <option value="">Report history</option>
              {history.map((h) => (
                <option value={h.id} key={h.id}>
                  {labels[h.options.mode]} ·{' '}
                  {docs.find((d) => d.id === h.options.document_ids[0])?.name} ·{' '}
                  {new Date(h.created_at).toLocaleString()}
                </option>
              ))}
            </select>
          </label>
        </div>
        {(compare || mode === 'collection') && docs.length > ids.length && (
          <details>
            <summary>
              Additional documents · {selected.length - ids.length} selected
            </summary>
            {docs
              .filter((d) => !ids.includes(d.id))
              .map((d) => (
                <label className="row check-line" key={d.id}>
                  <input
                    type="checkbox"
                    checked={scope.includes(d.id)}
                    disabled={selected.length >= 6 && !scope.includes(d.id)}
                    onChange={(e) =>
                      setScope(
                        e.target.checked
                          ? [...scope, d.id]
                          : scope.filter((id) => id !== d.id),
                      )
                    }
                  />
                  {d.name}
                </label>
              ))}
          </details>
        )}
        {mode === 'collection' && (
          <p>
            Select at least two ready documents for a set of cited summaries.
          </p>
        )}
        {compare && (
          <p>
            Review suspected contradictions against dates, units and context in
            the cited pages.
          </p>
        )}
        <div className="report-options">
          {Object.entries(compare ? compareModes : modes).map(([key, name]) => (
            <button
              key={key}
              aria-pressed={mode === key}
              onClick={() => setMode(key)}
            >
              {name}
            </button>
          ))}
        </div>
        <label>
          Focus (optional)
          <input
            placeholder="Prioritize a topic with hybrid search"
            value={focus}
            maxLength={300}
            onChange={(e) => setFocus(e.target.value)}
          />
        </label>
        <label className="row check-line">
          <input
            type="checkbox"
            checked={enhance}
            onChange={(e) => setEnhance(e.target.checked)}
          />
          Add AI synthesis using the configured provider
        </label>
        {enhance && (
          <small>
            The provider receives selected passages from each document.
            Unverified responses fall back to extracts.
          </small>
        )}
        <Action
          disabled={busy || !ready}
          icon={FileStack}
          onClick={() => run()}
        >
          {busy
            ? 'Preparing report…'
            : compare
              ? 'Generate comparison'
              : 'Generate summary'}
        </Action>
        {!ready && (
          <small>
            Choose{' '}
            {compare
              ? 'two to six extracted documents'
              : 'an extracted document'}{' '}
            to continue.
          </small>
        )}
        {error && <p role="alert">{error}</p>}
      </section>
      {current && !busy && (
        <section className="panel flow report-bar">
          <div className="row justify-between flex-wrap">
            <h2>
              {labels[current.options.mode]} · {current.status}
            </h2>
            <div className="row flex-wrap">
              {result && (
                <a
                  className="btn secondary"
                  href={'/api/v1/reports/' + current.id + '/pdf'}
                  download
                >
                  <Download />
                  Export PDF
                </a>
              )}
              <button
                className="textlink"
                aria-label="Delete report"
                onClick={remove}
              >
                <Trash2 />
                Delete
              </button>
            </div>
          </div>
          {current.options.focus && <p>Focus · {current.options.focus}</p>}
          {current.status === 'failed' && (
            <p role="alert">
              No usable evidence or processing was interrupted. Check extraction
              and retry.
            </p>
          )}
          {(current.status === 'failed' || result?.degraded) && (
            <Action icon={RefreshCw} secondary onClick={() => run(true)}>
              Retry report
            </Action>
          )}
        </section>
      )}
      {result?.comparison && <Comparison data={result} />}
      {result?.documents.map((doc) => (
        <Summary key={doc.id} doc={doc} mode={result.mode} />
      ))}
    </>
  )
}
