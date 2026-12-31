import Reports from '../components/Reports'
import { useState, useMemo } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { FileText, Columns2, ScanText } from 'lucide-react'
import { diffWords } from 'diff'
import { AddFiles, Empty, Title, Picker } from '../components/UI'
import { terms, useWorkspace } from '../features/workspace'
import { useExtraction } from '../features/extraction'

function useSelectedText(doc) {
  const { result, error, retry } = useExtraction(
    doc?.status === 'ready' ? doc.id : null,
  )
  const text = useMemo(
    () => result?.pages?.map((p) => p.content).join('\n\n') || '',
    [result],
  )
  let notice = null
  if (error) {
    notice = (
      <section className="panel" role="alert">
        {error}{' '}
        <button className="textlink" onClick={retry}>
          Retry
        </button>
      </section>
    )
  } else if (doc?.status === 'failed' || result?.status === 'failed') {
    notice = (
      <section className="panel" role="alert">
        Extraction failed.{' '}
        <Link className="textlink" to={'/documents/' + doc.id}>
          Review document
        </Link>
      </section>
    )
  } else if (doc && !result) {
    notice = (
      <p className="panel" role="status">
        {doc.status === 'ready' ? 'Loading text' : 'Waiting for extraction'} ·{' '}
        {doc.name}
      </p>
    )
  }
  return { text, notice }
}

function Source({ doc, n = 1 }) {
  return (
    <Link className="textlink" to={'/documents/' + doc.id + '?page=' + n}>
      <FileText />
      {doc.name}
      {doc.type === 'PDF' ? ' · Page ' + n : ''}
    </Link>
  )
}
export function Analysis() {
  const { docs } = useWorkspace()
  const [params, setParams] = useSearchParams()
  const doc = docs.find((d) => d.id === params.get('id')) || docs[0]
  const { text, notice } = useSelectedText(doc)
  const counts = useMemo(() => terms(text).slice(0, 12), [text])
  return (
    <main className="flow">
      <Title
        title="Document analysis"
        intro="Summarize extracted text, follow citations and review important terms."
      />
      {!doc ? (
        <section className="panel">
          <Empty>
            <AddFiles />
          </Empty>
        </section>
      ) : (
        <>
          <section className="panel flow">
            <Picker value={doc.id} onChange={(id) => setParams({ id })} />
            <Source doc={doc} />
          </section>
          <Reports key={doc.id} ids={[doc.id]} />
          {notice ||
            (!text.trim() ? (
              <Empty
                icon={ScanText}
                title="No selectable text"
                detail="Check the extraction status in My documents."
              />
            ) : (
              <>
                <div className="cards">
                  {[
                    ['Words', text.trim().split(/\s+/).length],
                    ['Characters', [...text].length],
                    [
                      'Unique words',
                      new Set(text.toLowerCase().trim().split(/\s+/)).size,
                    ],
                  ].map(([key, v]) => (
                    <div key={key} className="panel">
                      <p>{key}</p>
                      <h2>{v.toLocaleString()}</h2>
                    </div>
                  ))}
                </div>
                <section className="panel flow">
                  <h2>Frequent terms</h2>
                  <div className="row">
                    {counts.length ? (
                      counts.map(([word, count]) => (
                        <span className="chip" key={word}>
                          {word} · {count}
                        </span>
                      ))
                    ) : (
                      <p>No terms of four or more letters.</p>
                    )}
                  </div>
                </section>
                <section className="panel flow">
                  <h2>Opening passage</h2>
                  <p>
                    {text.slice(0, 600)}
                    {text.length > 600 ? '…' : ''}
                  </p>
                </section>
              </>
            ))}
        </>
      )}
    </main>
  )
}
export function Compare() {
  const { docs } = useWorkspace()
  const [left, setLeft] = useState('')
  const [right, setRight] = useState('')
  const { text: a, notice: leftNotice } = useSelectedText(
    docs.find((d) => d.id === left),
  )
  const { text: b, notice: rightNotice } = useSelectedText(
    docs.find((d) => d.id === right),
  )
  const result = useMemo(
    () =>
      a.trim() && b.trim() && a.length + b.length <= 80000
        ? diffWords(a, b, { timeout: 400, maxEditLength: 4000 })
        : null,
    [a, b],
  )
  return (
    <main className="flow">
      <Title
        title="Compare documents"
        intro="Compare findings across documents and inspect the original word changes."
      />
      <section className="panel pair">
        <Picker
          label="Original"
          value={left}
          exclude={right}
          onChange={setLeft}
        />
        <Picker
          label="Revision"
          value={right}
          exclude={left}
          onChange={setRight}
        />
      </section>
      {docs.length >= 2 && (
        <Reports key={left + right} ids={[left, right]} compare />
      )}
      {leftNotice ||
        rightNotice ||
        (result ? (
          <div className="pair">
            {['Removed', 'Added'].map((label, i) => (
              <section className="panel flow" key={label}>
                <h2>{label} words</h2>
                <div className="prose-text">
                  {result.map((part, j) =>
                    part.added ? (
                      i ? (
                        <ins key={j}>{part.value}</ins>
                      ) : null
                    ) : part.removed ? (
                      !i ? (
                        <del key={j}>{part.value}</del>
                      ) : null
                    ) : (
                      part.value
                    ),
                  )}
                </div>
              </section>
            ))}
          </div>
        ) : (
          <section className="panel">
            <Empty
              icon={Columns2}
              title={
                left && right
                  ? 'Comparison unavailable'
                  : 'Select two documents'
              }
              detail={
                left && right
                  ? 'Use two text-based files under 80,000 combined characters with fewer changes.'
                  : 'Choose two PDFs or Word files to compare.'
              }
            >
              {docs.length < 2 && <AddFiles />}
            </Empty>
          </section>
        ))}
    </main>
  )
}
