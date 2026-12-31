import Privacy from '../components/Privacy'
import EmbeddingStatus from '../components/EmbeddingStatus'
import Understanding from '../components/Understanding'
import ExtractedText from '../components/ExtractedText'
import { useExtraction } from '../features/extraction'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import {
  CloudUpload,
  Trash2,
  FileX2,
  Search,
  FileChartColumn,
  Files,
  ChevronLeft,
  ChevronRight,
  Download,
  CheckCircle2,
  CircleAlert,
  FileText,
} from 'lucide-react'
import {
  Action,
  AddFiles,
  Empty,
  FileRows,
  Title,
  Modal,
} from '../components/UI'
import {
  formats,
  useWorkspace,
  pageText,
  sizeLabel,
} from '../features/workspace'
import { openPdf } from '../features/read'
import { deleteDocument, documentError, uploadDocument } from '../api/documents'
import { useLibrary, usePreview } from '../features/library'
import { useAuth } from '../features/auth'

const initial = {
  search: '',
  file_type: '',
  status: '',
  sort: 'created_at',
  order: 'desc',
  page: 1,
}

export function Library() {
  const [filters, setFilters] = useState(initial)
  const { data, loading, error, retry } = useLibrary({
    ...filters,
    file_type: filters.file_type || undefined,
    status: filters.status || undefined,
    page_size: 10,
  })
  function filter(values) {
    setFilters((old) => ({ ...old, page: 1, ...values }))
  }
  return (
    <main className="flow">
      <Title
        title="My documents"
        intro="Your private library, saved across sessions."
      >
        <AddFiles />
      </Title>
      <section className="panel flow">
        <div className="library-filters">
          <input
            type="search"
            aria-label="Filter by name"
            placeholder="Search filenames…"
            maxLength={240}
            value={filters.search}
            onChange={(e) => filter({ search: e.target.value })}
          />
          <select
            aria-label="File type"
            value={filters.file_type}
            onChange={(e) => filter({ file_type: e.target.value })}
          >
            <option value="">All formats</option>
            {formats.map((f) => (
              <option key={f} value={f.toLowerCase()}>
                {f}
              </option>
            ))}
          </select>
          <select
            aria-label="Status"
            value={filters.status}
            onChange={(e) => filter({ status: e.target.value })}
          >
            <option value="">All statuses</option>
            {['Ready', 'Pending', 'Processing', 'Failed'].map((s) => (
              <option key={s} value={s.toLowerCase()}>
                {s}
              </option>
            ))}
          </select>
          <select
            aria-label="Sort by"
            value={filters.sort + ':' + filters.order}
            onChange={(e) => {
              const [sort, order] = e.target.value.split(':')
              filter({ sort, order })
            }}
          >
            <option value="created_at:desc">Newest first</option>
            <option value="created_at:asc">Oldest first</option>
            <option value="filename:asc">Name A–Z</option>
            <option value="filename:desc">Name Z–A</option>
            <option value="size_bytes:desc">Largest first</option>
            <option value="size_bytes:asc">Smallest first</option>
          </select>
        </div>
        {loading && <p role="status">Loading documents…</p>}
        {error && (
          <>
            <p role="alert">{error}</p>
            <Action secondary onClick={retry}>
              Retry
            </Action>
          </>
        )}
        {data &&
          (data.items.length ? (
            <>
              <FileRows items={data.items} />
              <div className="row justify-between">
                <small>
                  {data.total} {data.total === 1 ? 'document' : 'documents'} ·
                  Page {data.page} of {Math.ceil(data.total / data.page_size)}
                </small>
                <div className="row">
                  <button
                    className="icon"
                    aria-label="Previous results"
                    disabled={data.page === 1}
                    onClick={() => filter({ page: data.page - 1 })}
                  >
                    <ChevronLeft />
                  </button>
                  <button
                    className="icon"
                    aria-label="Next results"
                    disabled={data.page * data.page_size >= data.total}
                    onClick={() => filter({ page: data.page + 1 })}
                  >
                    <ChevronRight />
                  </button>
                </div>
              </div>
            </>
          ) : filters.file_type ||
            filters.search ||
            filters.status ||
            filters.page > 1 ? (
            <Empty
              icon={Search}
              title="No matches"
              detail="Try another file name or filter."
            >
              <Action secondary onClick={() => setFilters(initial)}>
                Reset filters
              </Action>
            </Empty>
          ) : (
            <Empty />
          ))}
      </section>
    </main>
  )
}

export function UploadPage() {
  const { notify } = useWorkspace()
  const { refresh } = useAuth()
  const [busy, setBusy] = useState(false)
  const [queue, setQueue] = useState([])
  const [version, setVersion] = useState(0)
  const { data, error, retry } = useLibrary({ page_size: 5 }, version)
  const [drag, setDrag] = useState(false)
  const input = useRef()
  const active = useRef()
  useEffect(() => () => active.current?.abort(), [])
  async function add(files) {
    if (active.current || !files.length || !data) return
    if (files.length > 20) {
      notify('Select up to 20 files per batch.', true)
      return
    }
    const controller = new AbortController()
    active.current = controller
    setBusy(true)
    setQueue(
      files.map((file) => ({ name: file.name, progress: 0, label: 'Waiting' })),
    )
    let added = 0
    for (const [index, file] of files.entries()) {
      if (controller.signal.aborted) return
      const update = (patch) =>
        setQueue((old) =>
          old.map((entry, i) => (i === index ? { ...entry, ...patch } : entry)),
        )
      if (file.size > data.max_upload_bytes || !file.size) {
        update({
          error: true,
          label:
            'Choose a nonempty file up to ' + sizeLabel(data.max_upload_bytes),
        })
        continue
      }
      try {
        update({ label: 'Uploading' })
        await uploadDocument(file, controller.signal, (progress) =>
          update({
            progress,
            label: progress === 100 ? 'Validating' : 'Uploading',
          }),
        )
        added++
        update({ progress: 100, label: 'Saved', done: true })
      } catch (err) {
        if (controller.signal.aborted) return
        update({ error: true, label: documentError(err) })
        if (err.response?.status === 401) {
          refresh()
          break
        }
      }
    }
    if (controller.signal.aborted) return
    active.current = null
    setBusy(false)
    if (added) setVersion((v) => v + 1)
    notify(
      added === files.length
        ? added + ' of ' + files.length + ' saved'
        : added + ' saved · ' + (files.length - added) + ' failed',
      added !== files.length,
    )
  }
  return (
    <main className="flow">
      <Title
        title="Upload documents"
        intro="Your files are saved to your private library."
      >
        <Action secondary to="/documents" icon={Files}>
          Open library
        </Action>
      </Title>
      <section className="panel flow">
        <div
          className={'drop ' + (drag ? 'drag' : '')}
          onDragOver={(e) => {
            e.preventDefault()
            setDrag(true)
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDrag(false)
            add([...e.dataTransfer.files])
          }}
        >
          <div className="empty-icon">
            <CloudUpload />
          </div>
          <h2>Drop your files here</h2>
          <p>
            PDF, DOCX, PNG or JPG{' '}
            {data && '· ' + sizeLabel(data.max_upload_bytes) + ' per file'}
          </p>
          {data && (
            <input
              hidden
              type="file"
              ref={input}
              multiple
              accept=".pdf,.docx,.jpg,.jpeg,.png"
              aria-label="Choose files"
              onChange={(e) => {
                add([...e.target.files])
                e.target.value = ''
              }}
            />
          )}
          <Action
            disabled={busy || !data}
            onClick={() => input.current.click()}
          >
            {busy ? 'Uploading…' : 'Browse files'}
          </Action>
        </div>
        <p className="note">
          Up to 20 files per batch · 100 pages per PDF · 16 MP per image. Keep
          this page open until uploads finish.
        </p>
        {error && (
          <>
            <p role="alert">{error}</p>
            <Action secondary onClick={retry}>
              Retry
            </Action>
          </>
        )}
        <div aria-live="polite">
          {queue.map((f, i) => (
            <div
              className="file-row"
              role={f.error ? 'alert' : undefined}
              key={i}
            >
              {f.error ? (
                <CircleAlert />
              ) : f.done ? (
                <CheckCircle2 />
              ) : (
                <FileText />
              )}
              <div className="min-w-0 grow">
                <strong className="block truncate">{f.name}</strong>
                <span>
                  {f.label}
                  {!f.done && !f.error ? ' · ' + f.progress + '%' : ''}
                </span>
                {!f.error && (
                  <progress
                    className="block w-full mt-1 accent-[#B84A2B] h-2"
                    aria-label={'Progress for ' + f.name}
                    max={100}
                    value={f.progress}
                  />
                )}
              </div>
            </div>
          ))}
        </div>
      </section>
      {data?.items.length > 0 && (
        <section className="panel">
          <h2>Recently uploaded</h2>
          <FileRows items={data.items} />
        </section>
      )}
    </main>
  )
}

function Preview({ doc, number }) {
  const ref = useRef()
  const [error, setError] = useState(false)
  useEffect(() => {
    if (doc.type === 'DOCX') return
    const element = ref.current
    if (doc.type !== 'PDF') {
      const url = URL.createObjectURL(doc.file)
      element.src = url
      return () => URL.revokeObjectURL(url)
    }
    let stopped = false,
      task
    async function paint() {
      task = await openPdf(doc.file)
      if (stopped) return task.destroy()
      const pdf = await task.promise
      const page = await pdf.getPage(number)
      if (stopped) return
      const base = page.getViewport({ scale: 1 })
      const viewport = page.getViewport({
        scale: 1400 / Math.max(base.width, base.height),
      })
      element.width = viewport.width
      element.height = viewport.height
      await page.render({ canvas: element, viewport }).promise
    }
    paint().catch(() => {
      if (!stopped) setError(true)
    })
    return () => {
      stopped = true
      task?.destroy()
    }
  }, [doc, number])
  if (error) return <p role="alert">This page could not be rendered.</p>
  if (doc.type === 'DOCX')
    return (
      <div className="prose-text">{pageText(doc) || 'No body text found.'}</div>
    )
  return doc.type === 'PDF' ? (
    <canvas
      className="mx-auto max-w-full"
      ref={ref}
      aria-label={'Page ' + number}
    />
  ) : (
    <img ref={ref} alt={doc.name} className="mx-auto max-h-[68vh]" />
  )
}

export function Details() {
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const { notify } = useWorkspace()
  const navigate = useNavigate()
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState('')
  const { doc, error, previewError, retry } = usePreview(id)
  const extraction = useExtraction(id)
  if (error)
    return (
      <main className="panel">
        <Empty title="Document unavailable" detail={error} icon={FileX2}>
          <div className="row">
            <Action secondary onClick={retry}>
              Retry
            </Action>
            <Action to="/documents">My documents</Action>
          </div>
        </Empty>
      </main>
    )
  if (!doc)
    return (
      <main className="panel" role="status">
        Opening document…
      </main>
    )
  const total = doc.pageCount || extraction.result?.pages.length || 0
  const status = extraction.result?.status || doc.status
  const n = Math.max(1, Math.min(total, parseInt(params.get('page'), 10) || 1))
  async function remove() {
    setBusy(true)
    setFailure('')
    try {
      await deleteDocument(id)
      navigate('/documents', { replace: true })
      notify('Document removed')
    } catch (err) {
      setFailure(documentError(err))
      setBusy(false)
    }
  }
  return (
    <main className="flow">
      <Link className="textlink" to="/documents">
        <Files /> My documents
      </Link>
      <Title
        title={doc.name}
        intro={
          doc.type +
          ' · ' +
          doc.size +
          ' · Uploaded ' +
          new Date(doc.created_at).toLocaleString()
        }
      >
        <div className="row">
          <a
            className="btn"
            href={'/api/v1/documents/' + doc.id + '/download'}
            download={doc.name}
          >
            <Download />
            Download
          </a>
          <Action secondary to={'/analysis?id=' + id} icon={FileChartColumn}>
            Analyze
          </Action>
          <button
            className="icon"
            aria-label="Remove file"
            onClick={() => {
              setFailure('')
              setConfirm(true)
            }}
          >
            <Trash2 />
          </button>
        </div>
      </Title>
      <section className="panel flow">
        <div className="row justify-between">
          <div className="row">
            <h2>{doc.type === 'DOCX' ? 'Body text' : 'Preview'}</h2>
            <span className={'status ' + status}>{status}</span>
          </div>
          {doc.type === 'PDF' && total > 0 && (
            <div className="row">
              <button
                className="icon"
                disabled={n === 1}
                aria-label="Previous page"
                onClick={() => setParams({ page: n - 1 })}
              >
                <ChevronLeft />
              </button>
              Page {n} of {total}
              <button
                className="icon"
                disabled={n === total}
                aria-label="Next page"
                onClick={() => setParams({ page: n + 1 })}
              >
                <ChevronRight />
              </button>
            </div>
          )}
        </div>
        {doc.type === 'DOCX' && status !== 'failed' ? (
          <p>Headings, paragraphs and tables appear in reading order below.</p>
        ) : previewError ? (
          <>
            <p role="alert">
              Preview unavailable. Retry or download the original.
            </p>
            <Action secondary onClick={retry}>
              Retry preview
            </Action>
          </>
        ) : (
          <Preview key={id + n} doc={doc} number={n} />
        )}
      </section>
      {status === 'ready' && (
        <Understanding
          key={id}
          id={id}
          isPdf={doc.type === 'PDF'}
          onPage={(page) => {
            setParams({ page })
            document
              .querySelector('.extraction')
              ?.scrollIntoView({ behavior: 'smooth', block: 'start' })
          }}
        />
      )}
      {status === 'ready' && <EmbeddingStatus key={'index-' + id} id={id} />}
      <Privacy key={'privacy-' + id} id={id} ready={status === 'ready'} />
      <ExtractedText state={extraction} number={n} />
      <section className="panel flow">
        <h2>File information</h2>
        <div>
          <p>MIME type</p>
          {doc.media_type}
        </div>
        <div>
          <p>SHA-256</p>
          <code>{doc.sha256}</code>
        </div>
      </section>
      {confirm && (
        <Modal
          title="Remove document?"
          close={() => {
            if (!busy) setConfirm(false)
          }}
        >
          <p>
            This permanently deletes {doc.name} and its stored original from
            your account.
          </p>
          {failure && <p role="alert">{failure}</p>}
          <div className="row">
            <Action disabled={busy} secondary onClick={() => setConfirm(false)}>
              Cancel
            </Action>
            <Action disabled={busy} onClick={remove}>
              {busy ? 'Removing…' : 'Remove document'}
            </Action>
          </div>
        </Modal>
      )}
    </main>
  )
}
