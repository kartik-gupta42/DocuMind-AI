import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Plus,
  Copy,
  RotateCcw,
  SendHorizontal,
  Square,
  Search,
  FileText,
  MessagesSquare,
  Sparkles,
  Pencil,
  Trash2,
} from 'lucide-react'
import { useAuth } from '../features/auth'
import { useWorkspace } from '../features/workspace'
import { Action, Empty, Title } from '../components/UI'
import { listDocuments } from '../api/documents'
import {
  conversations,
  createChat,
  renameChat,
  deleteChat,
  historyFor,
  suggestions,
  generate,
} from '../api/chat'

const configure =
  'Configure an LLM model and API key on the backend or enable a local provider. Search is still available.'
const errors = {
  503: configure,
  configuration: configure,
  401: 'Sign in again to continue.',
  404: 'Source or conversation unavailable. Refresh the page.',
  409: 'This chat changed or reached 50 turns. Reload it or start a new chat.',
  422: 'Enter a question of 1–32 words and select the required documents.',
  429: 'Too many requests. Wait a minute and retry.',
  rate_limited: 'The service is busy. Please retry shortly.',
  timeout: 'The provider timed out.',
  length: 'The context or response was too long. Try a shorter question.',
  citation:
    'The response could not be matched to the source text. Try a narrower question.',
  format:
    'The model returned an invalid answer. Try again or check structured output support.',
  provider:
    'The model provider is unavailable. Check the connection and model settings.',
}
function Sources({ items }) {
  if (!items?.length) return null
  return (
    <section className="evidence" aria-label="Source evidence">
      {items.map((c, i) => (
        <details key={i}>
          <summary>
            [{c.id}] {c.filename} · Page {c.page_number}
          </summary>
          <blockquote>{c.quote}</blockquote>
          <Link
            className="textlink"
            to={'/documents/' + c.document_id + '?page=' + c.page_number}
          >
            <FileText />
            Open page {c.page_number}
          </Link>
        </details>
      ))}
    </section>
  )
}
function Message({ item, again }) {
  const { notify } = useWorkspace()
  const assistant = item.role === 'assistant'
  async function copy() {
    try {
      await navigator.clipboard.writeText(item.content)
      notify('Answer copied')
    } catch {
      notify('Clipboard unavailable. Select the answer to copy.', true)
    }
  }
  return (
    <article className={'turn ' + item.role}>
      <div className="row">
        <strong>{assistant ? 'DocuMind AI' : 'You'}</strong>
        {item.model && <small>{item.model}</small>}
      </div>
      <p>{item.content}</p>
      <Sources items={item.citations} />
      {item.warnings?.map((w) => (
        <small key={w}>{w}</small>
      ))}
      {assistant && (
        <div className="row flex-wrap">
          <button className="textlink" onClick={copy}>
            <Copy />
            Copy
          </button>
          {again && (
            <button className="textlink" onClick={again}>
              <RotateCcw />
              Regenerate
            </button>
          )}
        </div>
      )}
    </article>
  )
}

export default function Chat() {
  const { user } = useAuth()
  return (
    <main className="flow assistant">
      <Title
        title="AI assistant"
        intro="Ask about your documents and check the evidence on each page."
      />
      {user ? (
        <Workspace />
      ) : (
        <section className="panel">
          <Empty
            title="Sign in to chat"
            detail="Your conversations are private."
          >
            <Action to="/login">Log in</Action>
          </Empty>
        </section>
      )}
    </main>
  )
}

function Workspace() {
  const { setDraft } = useWorkspace()
  const { refresh } = useAuth()
  const [list, setList] = useState(null),
    [docs, setDocs] = useState([]),
    [id, setId] = useState('')
  const [messages, setMessages] = useState([]),
    [ideas, setIdeas] = useState([])
  const [scope, setScope] = useState(''),
    [other, setOther] = useState(''),
    [task, setTask] = useState('ask')
  const [language, setLanguage] = useState('auto'),
    [style, setStyle] = useState('concise'),
    [question, setQuestion] = useState('')
  const [error, setError] = useState(''),
    [pending, setPending] = useState(''),
    [partial, setPartial] = useState([])
  const [retry, setRetry] = useState(null),
    [loading, setLoading] = useState(false),
    [revision, setRevision] = useState(0)
  const active = useRef(null),
    bottom = useRef(null)
  const busy = loading || !!pending
  const selected = list?.items.find((c) => c.id === id)
  function fail(e) {
    const code = e.response?.status || e.message
    if (String(code) === '401') refresh()
    setError(
      errors[code] ||
        'Unable to complete the request. Check the API and retry.',
    )
  }
  useEffect(() => {
    let live = true
    async function load() {
      const info = await conversations()
      const rows = []
      for (let page = 1; live; page++) {
        const data = await listDocuments({ page, page_size: 100 })
        rows.push(...data.items)
        if (!data.items.length || rows.length >= data.total) break
      }
      if (live) {
        setList(info)
        setDocs(rows)
        setError('')
      }
    }
    load().catch(() => {
      if (live) setError('Could not load conversations or documents.')
    })
    return () => {
      live = false
      active.current?.abort()
    }
  }, [revision])
  useEffect(() => {
    let live = true
    suggestions(scope)
      .then((data) => {
        if (live) setIdeas(data)
      })
      .catch(() => {
        if (live) setIdeas([])
      })
    return () => {
      live = false
    }
  }, [scope])
  useEffect(() => {
    if (messages.length || pending)
      bottom.current?.scrollIntoView({ block: 'nearest' })
  }, [messages, pending, partial])

  function reset() {
    setMessages([])
    setId('')
    setQuestion('')
    setError('')
    setRetry(null)
    setScope('')
    setOther('')
    setTask('ask')
  }
  async function open(cid) {
    setLoading(true)
    setError('')
    setRetry(null)
    try {
      const rows = await historyFor(cid)
      reset()
      setMessages(rows)
      setId(cid)
      const last = rows.at(-2)
      if (last?.task) {
        setScope(last.document_ids[0] || '')
        setOther(last.document_ids[1] || '')
        setTask(last.task)
        setLanguage(last.language)
        setStyle(last.style)
      }
    } catch (e) {
      fail(e)
    } finally {
      setLoading(false)
    }
  }
  async function manage(action) {
    const name =
      action === 'rename'
        ? window.prompt('Conversation title', selected.title)?.trim()
        : ''
    if (
      action === 'rename'
        ? !name
        : !window.confirm(
            action === 'clear'
              ? 'Clear all messages in this chat?'
              : 'Delete this conversation?',
          )
    )
      return
    setLoading(true)
    try {
      if (name) await renameChat(id, name)
      else {
        await deleteChat(id, action === 'clear')
        if (action === 'clear') setMessages([])
        else reset()
      }
      setList(await conversations())
      setRetry(null)
      setError('')
    } catch (e) {
      fail(e)
    } finally {
      setLoading(false)
    }
  }
  async function send(body) {
    if (busy || active.current) return
    const control = new AbortController()
    active.current = control
    setError('')
    setRetry(null)
    setPartial([])
    setPending('Preparing your question…')
    try {
      let cid = id
      if (!cid) {
        const chat = await createChat(body.question.slice(0, 90))
        cid = chat.id
        setId(cid)
        setList((prev) => ({ ...prev, items: [chat, ...prev.items] }))
      }
      const pair = await generate(cid, body, control.signal, (event, data) => {
        if (event === 'status') setPending(data)
        if (event === 'claim') setPartial((old) => [...old, data])
      })
      setMessages((old) => [
        ...(body.regenerate ? old.slice(0, -2) : old),
        ...pair,
      ])
      if (!body.regenerate) setQuestion('')
      setList((prev) => ({
        ...prev,
        items: [
          ...prev.items.filter((c) => c.id === cid),
          ...prev.items.filter((c) => c.id !== cid),
        ],
      }))
    } catch (e) {
      if (!control.signal.aborted) {
        fail(e)
        setRetry(body)
      } else setError('Generation stopped.')
    } finally {
      active.current = null
      setPending('')
      setPartial([])
    }
  }
  function submit(e) {
    e.preventDefault()
    const text =
      question.trim() ||
      (task === 'summarize'
        ? 'Summarize the main points.'
        : task === 'compare'
          ? 'Compare the facts and highlight conflicts.'
          : '')
    if (text)
      send({
        question: text,
        task,
        document_ids: [scope, task === 'compare' ? other : ''].filter(Boolean),
        language,
        style,
      })
  }
  function regenerate() {
    const { content, document_ids, task, language, style } = messages.at(-2)
    send({
      question: content,
      document_ids,
      task,
      language,
      style,
      regenerate: messages.at(-1).id,
    })
  }
  if (!list)
    return (
      <div className="panel" role="status">
        {error || 'Loading conversations…'}
        {error && (
          <Action onClick={() => setRevision((n) => n + 1)}>Retry</Action>
        )}
      </div>
    )
  return (
    <div className="chat-grid">
      <section aria-label="Conversation history" className="panel chats">
        <Action disabled={busy} icon={Plus} onClick={reset}>
          New chat
        </Action>
        <h3>Conversations</h3>
        <div className="chat-list">
          {list.items.length ? (
            list.items.map((c) => (
              <button
                key={c.id}
                disabled={busy}
                aria-current={c.id === id}
                onClick={() => open(c.id)}
              >
                <MessagesSquare />
                <span>{c.title}</span>
              </button>
            ))
          ) : (
            <small>Saved chats will appear here.</small>
          )}
        </div>
      </section>
      <section className="panel flow thread">
        <div className="row justify-between flex-wrap">
          <h2>{selected?.title || 'New conversation'}</h2>
          {selected && (
            <div className="row flex-wrap">
              <button
                className="textlink"
                disabled={busy}
                onClick={() => manage('rename')}
              >
                <Pencil />
                Rename
              </button>
              <button
                className="textlink"
                disabled={busy}
                onClick={() => manage('clear')}
              >
                Clear history
              </button>
              <button
                className="textlink"
                disabled={busy}
                onClick={() => manage('delete')}
              >
                <Trash2 />
                Delete
              </button>
            </div>
          )}
        </div>
        {!list.configured ? (
          <p role="status">{configure}</p>
        ) : (
          <small>
            {list.local
              ? 'Local model'
              : 'External provider receives your question and selected passages'}{' '}
            · {list.model}
          </small>
        )}
        <div className="chat-options">
          <label>
            Task
            <select
              disabled={busy}
              value={task}
              onChange={(e) => setTask(e.target.value)}
            >
              <option value="ask">Ask a question</option>
              <option value="summarize">Summarize passages</option>
              <option value="compare">Compare documents</option>
            </select>
          </label>
          <label>
            Sources
            <select
              disabled={busy}
              value={scope}
              onChange={(e) => {
                setScope(e.target.value)
                setOther('')
              }}
            >
              <option value="">
                {task === 'ask' ? 'All documents' : 'Choose a document'}
              </option>
              {docs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </label>
          {task === 'compare' && (
            <label>
              Compare with
              <select
                disabled={busy}
                value={other}
                onChange={(e) => setOther(e.target.value)}
              >
                <option value="">Choose another file</option>
                {docs
                  .filter((d) => d.id !== scope)
                  .map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
              </select>
            </label>
          )}
          <label>
            Answer language
            <select
              disabled={busy}
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
            >
              <option value="auto">Automatic</option>
              <option>English</option>
              <option>Hindi</option>
            </select>
          </label>
          <label>
            Length
            <select
              disabled={busy}
              value={style}
              onChange={(e) => setStyle(e.target.value)}
            >
              <option value="concise">Concise</option>
              <option value="detailed">Detailed</option>
            </select>
          </label>
        </div>
        {task === 'summarize' && (
          <small>
            Summaries cover the passages retrieved for this question.
          </small>
        )}
        <div className="turns">
          {loading ? (
            <p role="status">Loading…</p>
          ) : !messages.length && !pending ? (
            <div className="chat-start">
              <Sparkles />
              <h3>
                {docs.length
                  ? 'What would you like to find?'
                  : 'Start with a document'}
              </h3>
              {!docs.length ? (
                <Action to="/upload">Upload documents</Action>
              ) : (
                ideas.map((q) => (
                  <button key={q} onClick={() => setQuestion(q)}>
                    {q}
                  </button>
                ))
              )}
            </div>
          ) : (
            messages.map((m, i) => (
              <Message
                key={m.id}
                item={m}
                again={
                  !busy && i === messages.length - 1 && messages.at(-2)?.task
                    ? regenerate
                    : null
                }
              />
            ))
          )}
          {pending && (
            <div role="status" className="turn">
              <strong>{pending}</strong>
              {partial.map((p, i) => (
                <p key={i}>
                  {p.text} [{p.id}]
                </p>
              ))}
              <Sources items={partial} />
            </div>
          )}
          <div ref={bottom} />
        </div>
        {error && (
          <div role="alert">
            {error}{' '}
            {retry && (
              <button className="textlink" onClick={() => send(retry)}>
                Retry
              </button>
            )}
          </div>
        )}
        <form className="composer" onSubmit={submit}>
          <textarea
            aria-label="Question"
            placeholder="Ask in English or Hindi…"
            rows={3}
            maxLength={500}
            value={question}
            disabled={busy}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (
                e.key === 'Enter' &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault()
                e.currentTarget.form
                  .querySelector('button[type=submit]')
                  ?.click()
              }
            }}
          />
          <div className="row flex-wrap justify-between">
            {!busy && (
              <Link
                className="textlink"
                to="/search"
                onClick={() => setDraft({ query: question.trim(), scope })}
              >
                <Search />
                Open keyword search
              </Link>
            )}
            {pending ? (
              <Action
                type="button"
                secondary
                icon={Square}
                onClick={() => active.current?.abort()}
              >
                Stop generation
              </Action>
            ) : (
              <Action
                type="submit"
                icon={SendHorizontal}
                disabled={
                  busy ||
                  !list.configured ||
                  !docs.length ||
                  (task === 'ask' ? !question.trim() : !scope) ||
                  (task === 'compare' && !other)
                }
              >
                Send
              </Action>
            )}
          </div>
        </form>
      </section>
    </div>
  )
}
