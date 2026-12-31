import { useState } from 'react'
import {
  AlignLeft,
  ArrowRight,
  CaseSensitive,
  ChartNoAxesColumn,
  FileText,
  LoaderCircle,
  LockKeyhole,
  Pilcrow,
} from 'lucide-react'
import { getStats } from '../api/client'

const metrics = [
  ['words', 'Words', AlignLeft],
  ['characters', 'Characters', CaseSensitive],
  ['paragraphs', 'Paragraphs', Pilcrow],
]

export default function Inspector() {
  const [text, setText] = useState('')
  const [stats, setStats] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const length = Array.from(text).length

  function edit(value) {
    setText(value)
    setStats(null)
    setError('')
  }

  async function inspect(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setStats(null)
    try {
      setStats(await getStats(text))
    } catch (err) {
      const wait = Number(err.response?.headers['retry-after'])
      const messages = {
        403: 'This browser origin is not allowed by the API.',
        408: 'The request timed out. Please try again.',
        413: 'This text exceeds the server’s request size limit.',
        422: 'Enter 1 to 20,000 nonblank characters without null bytes.',
        429:
          wait > 0
            ? `Too many requests. Try again in ${wait} seconds.`
            : 'Too many requests. Please wait before retrying.',
      }
      setError(
        messages[err.response?.status] ||
          'Couldn’t get counts. Check that FastAPI is running and try again.',
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="flow">
      <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">
        Text inspector
      </h1>
      <p className="text-muted">
        Paste English or Hindi text to measure the length and structure of your
        document.
      </p>
      <div className="grid items-start gap-6 md:grid-cols-[1.9fr_1fr]">
        <form className="panel" onSubmit={inspect}>
          <div className="flex items-center justify-between">
            <label htmlFor="content" className="heading">
              <FileText />
              Your text
            </label>
            <button
              type="button"
              disabled={!text || busy}
              onClick={() => edit('')}
              className="text-sm font-medium text-accent hover:underline"
            >
              Clear
            </button>
          </div>
          <textarea
            id="content"
            value={text}
            readOnly={busy}
            onChange={(e) => edit(e.target.value)}
            placeholder="Type or paste your text here…"
            className="mt-5 block h-64 w-full rounded-xl border border-line bg-canvas p-4 leading-7 outline-accent placeholder:text-muted"
          />
          <div className="mt-5 flex flex-wrap items-center justify-between gap-4">
            <span
              className={`text-xs tabular-nums ${length > 20000 ? 'text-red-500' : 'text-muted'}`}
            >
              {length.toLocaleString('en-US')} / 20,000
            </span>
            <button
              disabled={busy || !text.trim() || length > 20000}
              className="flex items-center gap-3 rounded-xl bg-[#B84A2B] px-5 py-3 text-sm font-semibold text-white hover:bg-[#96391F]"
            >
              {busy ? (
                <>
                  Inspecting <LoaderCircle className="animate-spin" />
                </>
              ) : (
                <>
                  Inspect text <ArrowRight />
                </>
              )}
            </button>
          </div>
          {error && (
            <p role="alert" className="mt-4 text-sm text-red-500">
              {error}
            </p>
          )}
        </form>
        <section className="panel" aria-live="polite">
          <h2 className="heading">
            <ChartNoAxesColumn />
            Text statistics
          </h2>
          <dl className="my-5 divide-y divide-line">
            {metrics.map(([key, label, Icon]) => (
              <div key={key} className="flex items-center justify-between py-5">
                <dt className="flex items-center gap-3 text-sm text-muted">
                  <Icon />
                  {label}
                </dt>
                <dd className="text-2xl font-semibold tabular-nums">
                  {stats ? stats[key].toLocaleString('en-US') : '—'}
                </dd>
              </div>
            ))}
          </dl>
          <p className="text-sm leading-6 text-muted">
            {stats
              ? 'Spaces count as characters. Blank lines separate paragraphs.'
              : 'Inspect your text to see the counts here.'}
          </p>
        </section>
      </div>
      <p className="mt-5 flex items-center gap-2 text-xs text-muted">
        <LockKeyhole />
        The local API processes text without saving it.
      </p>
    </main>
  )
}
