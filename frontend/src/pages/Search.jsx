import { useEffect, useState, useRef } from 'react'
import { Link } from 'react-router-dom'
import {
  Search,
  FileText,
  ArrowUpRight,
  Layers,
  ScanText,
  BrainCircuit,
  ArrowDownWideNarrow,
} from 'lucide-react'
import { Action, AddFiles, Empty, Title } from '../components/UI'
import { useWorkspace } from '../features/workspace'
import { useAuth } from '../features/auth'
import { search } from '../api/search'
import { listDocuments, documentError } from '../api/documents'

const modes = [
  ['hybrid', 'Hybrid', Layers],
  ['semantic', 'Semantic', BrainCircuit],
  ['keyword', 'Keyword', ScanText],
]
const tips = {
  hybrid:
    'Combine meaning and keywords. Use double quotes for an exact phrase.',
  semantic: 'Find related ideas, even when the wording or language differs.',
  keyword:
    'Rank passages by matching words. Use double quotes for an exact phrase.',
}
function Preview({ hit, terms }) {
  const [expanded, setExpanded] = useState(false)
  const content = hit.chunk_text
  const pattern = /[\p{L}\p{N}][\p{L}\p{N}\p{M}]*/gu
  const match = (word) =>
    hit.bm25 != null && terms.includes(word.normalize('NFC').toLowerCase())
  const first =
    Array.from(content.matchAll(pattern)).find((item) => match(item[0]))
      ?.index || 0
  const start = expanded
    ? 0
    : Math.max(0, Math.min(first - 100, content.length - 440))
  const end = expanded ? content.length : start + 440
  const excerpt = content.slice(start, end)
  return (
    <>
      <p>
        {start > 0 ? '…' : ''}
        {excerpt
          .split(/([\p{L}\p{N}][\p{L}\p{N}\p{M}]*)/gu)
          .map((part, i) => (match(part) ? <mark key={i}>{part}</mark> : part))}
        {end < content.length ? '…' : ''}
      </p>
      {content.length > 440 && (
        <button
          className="textlink"
          aria-expanded={expanded}
          onClick={() => setExpanded(!expanded)}
        >
          {expanded ? 'Show less' : 'Read full passage'}
        </button>
      )}
    </>
  )
}

const pageSize = 5

function Explanation({ hit, terms }) {
  const tokens = new Set(
    hit.chunk_text
      .normalize('NFC')
      .toLowerCase()
      .match(/[\p{L}\p{N}][\p{L}\p{N}\p{M}]*/gu) || [],
  )
  const matches = terms.filter((term) => tokens.has(term))
  return (
    <details>
      <summary className="textlink">Why this result?</summary>
      {hit.keyword_rank != null && (
        <p>
          Keyword rank {hit.keyword_rank}.
          {matches.length > 0 &&
            ' Matching terms include ' + matches.join(', ') + '.'}
          {hit.phrase_match && ' The normalized phrase appears in order.'}
        </p>
      )}
      {hit.semantic_rank != null && (
        <p>
          Meaning rank {hit.semantic_rank}. The passage met the similarity
          threshold for this query.
        </p>
      )}
      {hit.method === 'hybrid' && (
        <p>Both rankings contributed to this passage’s position.</p>
      )}
      {hit.rerank_score != null && (
        <p>The reranker also scored the question and passage together.</p>
      )}
    </details>
  )
}

function Passage({ hit, terms }) {
  const href = '/documents/' + hit.document_id + '?page=' + hit.page_number
  return (
    <article className="panel flow passage">
      <div className="row justify-between flex-wrap">
        <Link className="textlink" to={href}>
          <FileText />
          {hit.citation}
        </Link>
        <small>
          #{hit.rank} · {hit.method}
        </small>
      </div>
      {hit.heading && <h3>{hit.heading}</h3>}
      <Preview hit={hit} terms={terms} />
      <Explanation hit={hit} terms={terms} />
      <div className="row justify-between flex-wrap">
        <div className="row flex-wrap">
          {hit.cosine != null && <small>Cosine {hit.cosine.toFixed(3)}</small>}
          {hit.bm25 != null && <small>BM25 {hit.bm25.toFixed(2)}</small>}
          {hit.rrf != null && <small>RRF {hit.rrf.toFixed(4)}</small>}
          {hit.rerank_score != null && (
            <small>Reranker {hit.rerank_score.toFixed(2)}</small>
          )}
        </div>
        <Link className="textlink" to={href}>
          Open document <ArrowUpRight />
        </Link>
      </div>
    </article>
  )
}

export default function SearchPage() {
  const { user, refresh } = useAuth()
  const { draft, setDraft, setSearches } = useWorkspace()
  const [query, setQuery] = useState(draft?.query || '')
  const [scope, setScope] = useState(draft?.scope || '')
  const [mode, setMode] = useState(draft ? 'keyword' : 'hybrid')
  const [fileType, setFileType] = useState('')
  const [pageNumber, setPageNumber] = useState('')
  const [rerank, setRerank] = useState(false)
  const [docs, setDocs] = useState(null)
  const [listError, setListError] = useState('')
  const [revision, setRevision] = useState(0)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const active = useRef(null)
  const timer = useRef(null)
  const uid = user?.id
  useEffect(() => {
    setDraft(null)
    return () => {
      active.current?.abort()
      clearTimeout(timer.current)
    }
  }, [setDraft])
  useEffect(() => {
    if (!uid) return
    const control = new AbortController()
    async function load() {
      const rows = []
      for (let page = 1; ; page++) {
        const data = await listDocuments(
          { page, page_size: 100 },
          control.signal,
        )
        rows.push(...data.items)
        if (!data.items.length || rows.length >= data.total) break
      }
      if (!control.signal.aborted) setDocs(rows)
    }
    load().catch((e) => {
      if (control.signal.aborted) return
      if (e.response?.status === 401) refresh()
      setListError(documentError(e))
    })
    return () => control.abort()
  }, [uid, refresh, revision])

  function clear() {
    active.current?.abort()
    clearTimeout(timer.current)
    setResult(null)
    setError('')
    setBusy(false)
  }
  function submit(event) {
    event.preventDefault()
    loadResults(0)
  }
  function loadResults(offset) {
    clear()
    if (!query.trim()) return
    const controller = new AbortController()
    active.current = controller
    setBusy(true)
    async function run(attempt) {
      try {
        const data = await search(
          {
            query: query.trim(),
            mode,
            offset,
            top_k: pageSize,
            file_type: fileType || null,
            document_id: scope || null,
            page_number: pageNumber ? Number(pageNumber) : null,
            rerank,
          },
          controller.signal,
        )
        if (controller.signal.aborted) return
        setResult(data)
        if (!attempt) setSearches((n) => n + 1)
        if (data.pending && attempt < 18)
          timer.current = setTimeout(() => run(attempt + 1), 5000)
      } catch (e) {
        if (controller.signal.aborted) return
        const code = e.response?.status
        if (code === 401) refresh()
        setError(
          code === 422
            ? 'Enter 1–32 words, up to 500 characters.'
            : code === 503
              ? 'Search service unavailable. Try keyword mode or retry later.'
              : documentError(e),
        )
      } finally {
        if (!controller.signal.aborted) setBusy(false)
      }
    }
    run(0)
  }
  return (
    <main className="flow search-page">
      <Title
        title="Semantic search"
        intro="Search your documents in English or Hindi."
      />
      {!uid ? (
        <section className="panel">
          <Empty
            title="Sign in to search"
            detail="Search your private library and open the source page."
          >
            <Action to="/login">Log in</Action>
          </Empty>
        </section>
      ) : listError ? (
        <section className="panel">
          <p role="alert">{listError}</p>
          <Action
            onClick={() => {
              setListError('')
              setRevision((n) => n + 1)
            }}
          >
            Retry
          </Action>
        </section>
      ) : !docs ? (
        <section className="panel" role="status">
          Loading your library…
        </section>
      ) : !docs.length ? (
        <section className="panel">
          <Empty>
            <AddFiles />
          </Empty>
        </section>
      ) : (
        <>
          <form className="panel flow" onSubmit={submit}>
            <div className="mode-switch" role="group" aria-label="Search mode">
              {modes.map(([key, name, Icon]) => (
                <button
                  type="button"
                  key={key}
                  aria-pressed={mode === key}
                  onClick={() => {
                    clear()
                    setMode(key)
                  }}
                >
                  <Icon />
                  {name}
                </button>
              ))}
            </div>
            <div className="row query-line">
              <input
                type="search"
                aria-label="Search phrase"
                value={query}
                onChange={(e) => {
                  clear()
                  setQuery(e.target.value)
                }}
                maxLength={500}
                placeholder="Search for a topic or phrase…"
              />
              <Action icon={Search} disabled={busy || !query.trim()}>
                {busy ? 'Searching…' : 'Search'}
              </Action>
            </div>
            <p>{tips[mode]}</p>
            <div className="row flex-wrap justify-between">
              <label>
                Page
                <input
                  style={{ maxWidth: 100 }}
                  type="number"
                  min="1"
                  max="100"
                  placeholder="All"
                  value={pageNumber}
                  onChange={(e) => {
                    clear()
                    setPageNumber(e.target.value)
                  }}
                />
              </label>
              <label>
                File format
                <select
                  value={fileType}
                  onChange={(event) => {
                    clear()
                    setFileType(event.target.value)
                  }}
                >
                  <option value="">All formats</option>
                  <option value="pdf">PDF</option>
                  <option value="docx">DOCX</option>
                  <option value="jpg">JPG / JPEG</option>
                  <option value="png">PNG</option>
                </select>
              </label>
              <label className="scope">
                Search within
                <select
                  value={scope}
                  onChange={(e) => {
                    clear()
                    setScope(e.target.value)
                  }}
                >
                  <option value="">All documents</option>
                  {docs.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                aria-pressed={rerank}
                className="pair-toggle"
                onClick={() => {
                  clear()
                  setRerank(!rerank)
                }}
              >
                <ArrowDownWideNarrow />
                Rerank results <span>{rerank ? 'On' : 'Off'}</span>
              </button>
            </div>
          </form>
          {error && (
            <div className="panel" role="alert">
              {error}
            </div>
          )}
          {busy ? (
            <p role="status">Searching indexed passages…</p>
          ) : result ? (
            <>
              {result.warnings.map((msg) => (
                <p key={msg} role="status">
                  {msg}
                </p>
              ))}
              {result.pending > 0 && (
                <p role="status">
                  Indexing {result.pending} document(s). Results may change.
                </p>
              )}
              {result.results.length ? (
                <>
                  <h2 role="status">
                    {result.has_more || result.offset
                      ? 'Passages ' +
                        (result.offset + 1) +
                        '–' +
                        (result.offset + result.results.length)
                      : result.results.length +
                        (result.results.length === 1
                          ? ' matching passage'
                          : ' matching passages')}
                  </h2>
                  {(result.has_more || result.offset > 0) && (
                    <div
                      className="row flex-wrap"
                      role="group"
                      aria-label="Result pages"
                    >
                      <Action
                        secondary
                        disabled={!result.offset}
                        onClick={() => loadResults(result.offset - pageSize)}
                      >
                        Previous results
                      </Action>
                      <Action
                        secondary
                        disabled={!result.has_more}
                        onClick={() => loadResults(result.offset + pageSize)}
                      >
                        Next results
                      </Action>
                    </div>
                  )}
                  {result.results.map((item) => (
                    <Passage
                      key={item.chunk_id}
                      hit={item}
                      terms={result.terms}
                    />
                  ))}
                </>
              ) : (
                !result.pending && (
                  <section className="panel">
                    {result.offset > 0 && (
                      <Action secondary onClick={() => loadResults(0)}>
                        Back to first results
                      </Action>
                    )}
                    <Empty
                      title="No matching passages"
                      detail="Try another phrase or check the vector index in My documents."
                    />
                  </section>
                )
              )}
            </>
          ) : (
            !error && (
              <section className="panel">
                <Empty
                  icon={Search}
                  title="Search your library"
                  detail="Open any result to check the original page."
                />
              </section>
            )
          )}
        </>
      )}
    </main>
  )
}
