import { useEffect, useState, useRef } from 'react'
import { Link } from 'react-router-dom'
import cytoscape from 'cytoscape'
import { Plus, Minus, Maximize, FileText } from 'lucide-react'
import { api } from '../api/client'
import { useAuth } from '../features/auth'
import { useWorkspace } from '../features/workspace'
import { Title, AddFiles } from '../components/UI'
import './Graph.css'

const colors = {
  Document: '#B84A2B',
  Person: '#526B50',
  Organization: '#526B50',
  Location: '#D98B56',
  Algorithm: '#b86516',
  Dataset: '#B84A2B',
  Technology: '#526B50',
}
function Network({ data, select, active }) {
  const host = useRef(null),
    graph = useRef(null)
  const { dark } = useWorkspace()
  useEffect(() => {
    const cy = cytoscape({
      container: host.current,
      elements: [
        ...data.nodes.map((n) => ({
          data: { ...n, color: colors[n.kind] || '#71645B' },
        })),
        ...data.edges.map(({ source, target, kind }) => ({
          data: { source, target, kind },
        })),
      ],
      style: [
        {
          selector: 'node',
          style: {
            label: 'data(name)',
            'background-color': 'data(color)',
            'font-size': 15,
            'text-valign': 'bottom',
            'text-background-color': dark ? '#292421' : '#F7F0E6',
            'text-background-opacity': 0.94,
            'text-background-padding': 2,
            'text-background-shape': 'roundrectangle',
            color: dark ? '#F7F0E6' : '#292421',
            'text-margin-y': 5,
            'text-wrap': 'ellipsis',
            'text-max-width': 124,
          },
        },
        {
          selector: 'node[kind="Document"]',
          style: { shape: 'round-rectangle', width: 48, height: 36 },
        },
        {
          selector: '.active',
          style: { 'border-width': 4, 'border-color': '#D98B56' },
        },
        {
          selector: 'edge',
          style: {
            width: 1.5,
            'curve-style': 'bezier',
            'target-arrow-shape': 'triangle',
            'line-color': '#AC9989',
            'target-arrow-color': '#AC9989',
          },
        },
        {
          selector: 'edge[kind != "MENTIONS"]',
          style: {
            width: 3,
            'line-color': '#526B50',
            'target-arrow-color': '#526B50',
          },
        },
      ],
      layout:
        data.nodes.length <= 12
          ? {
              name: 'circle',
              radius: Math.max(103, data.nodes.length * 18),
              startAngle: Math.PI * 1.5,
              padding: 18,
            }
          : { name: 'concentric', minNodeSpacing: 92, padding: 18 },
      minZoom: 0.025,
      maxZoom: 3,
    })
    graph.current = cy
    cy.on('tap', 'node', (e) => select(e.target.id()))
    cy.on('tap', 'edge', (e) => select(e.target.target().id()))
    const observer = new ResizeObserver(() => {
      cy.resize()
      cy.fit(undefined, 18)
    })
    observer.observe(host.current)
    return () => {
      observer.disconnect()
      cy.destroy()
    }
  }, [data, select, dark])
  useEffect(() => {
    const cy = graph.current
    cy.elements().removeClass('active')
    cy.getElementById(active).addClass('active')
  }, [active, data, dark])
  function zoom(amount) {
    const cy = graph.current
    cy.zoom({
      level: cy.zoom() * amount,
      renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
    })
  }
  return (
    <div className="network">
      <div className="netmap" ref={host} aria-label="Entity network" />
      <div className="netbuttons">
        <button aria-label="Zoom in" onClick={() => zoom(1.4)}>
          <Plus />
        </button>
        <button aria-label="Zoom out" onClick={() => zoom(1 / 1.4)}>
          <Minus />
        </button>
        <button
          aria-label="Fit graph"
          onClick={() => graph.current.fit(undefined, 18)}
        >
          <Maximize />
        </button>
      </div>
    </div>
  )
}

export default function Graph() {
  const { user } = useAuth()
  const [hi, setHi] = useState(false)
  const t = (en, h) => (hi ? h : en)
  const [params, filter] = useState({})
  const [result, setResult] = useState(null)
  const [selected, select] = useState('')
  const id = user?.id
  useEffect(() => {
    if (!id) return
    const controller = new AbortController()
    let timer
    async function fetchGraph() {
      try {
        const { data } = await api.get('/graph', {
          params,
          signal: controller.signal,
        })
        if (controller.signal.aborted) return
        setResult({ data, params, id })
        if (data.pending) timer = setTimeout(fetchGraph, 2200)
      } catch {
        if (!controller.signal.aborted) setResult({ error: true, id, params })
      }
    }
    timer = setTimeout(fetchGraph, params.q ? 280 : 0)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [params, id])
  const current = result?.id === id && result?.params === params ? result : null
  const data = current?.data
  const nodes = data?.nodes || []
  const byId = new Map(nodes.map((n) => [n.id, n]))
  const active = byId.get(selected) || nodes[0]
  const links = data?.edges.filter((e) =>
    [e.source, e.target].includes(active?.id),
  )
  const files = nodes.filter((n) => n.kind === 'Document')
  const reset = () => {
    select('')
    filter({})
  }
  return (
    <main className="flow">
      <Title
        title={t('Knowledge graph', 'ज्ञान ग्राफ़')}
        intro={t(
          'Explore entities and follow each relationship to its source.',
          'इकाइयों और संबंधों के मूल स्रोत देखें।',
        )}
      />
      {!user ? (
        <Link className="textlink" to="/login">
          Sign in to explore your library
        </Link>
      ) : (
        <>
          <section className="panel netfilters">
            <input
              aria-label="Search entities"
              placeholder={t('Search entities…', 'इकाई खोजें…')}
              maxLength={120}
              value={params.q || ''}
              onChange={(e) => filter({ kind: params.kind, q: e.target.value })}
            />
            <select
              aria-label="Entity type"
              value={params.kind || ''}
              onChange={(e) =>
                filter({ q: params.q, kind: e.target.value || undefined })
              }
            >
              <option value="">{t('All types', 'सभी प्रकार')}</option>
              {result?.id === id &&
                result.data?.kinds.map((k) => <option key={k}>{k}</option>)}
            </select>
            <select
              aria-label="Graph language"
              value={hi ? 'hi' : 'en'}
              onChange={(e) => setHi(e.target.value === 'hi')}
            >
              <option value="en">English</option>
              <option value="hi">हिन्दी</option>
            </select>
            <button className="textlink" onClick={reset}>
              {t('Reset', 'रीसेट')}
            </button>
          </section>
          {!current ? (
            <p role="status">Loading graph…</p>
          ) : current.error ? (
            <p role="alert">
              Unable to load the graph.{' '}
              <button
                className="textlink"
                onClick={() => filter({ ...params })}
              >
                Retry
              </button>
            </p>
          ) : (
            <>
              {!!data.pending && (
                <p role="status">
                  {t('Indexing documents…', 'दस्तावेज़ संसाधित हो रहे हैं…')}
                </p>
              )}
              {!active ? (
                <section className="panel flow">
                  <h2>{t('No matching entities', 'कोई इकाई नहीं मिली')}</h2>
                  <AddFiles />
                </section>
              ) : (
                <>
                  <div className="netgrid">
                    <section className="panel flow">
                      <Network data={data} select={select} active={active.id} />
                      <div className="netfiles">
                        {files.map((f) => (
                          <Link
                            className="textlink"
                            key={f.id}
                            to={'/documents/' + f.id}
                          >
                            <FileText />
                            {f.name}
                          </Link>
                        ))}
                      </div>
                      <small>
                        {nodes.length} {t('nodes', 'नोड')} · {data.edges.length}{' '}
                        {t('relationships', 'संबंध')}{' '}
                        {data.truncated &&
                          ' · First 300 evidence records shown'}
                      </small>
                    </section>
                    <section className="panel flow netdetails">
                      <select
                        aria-label="Selected entity"
                        value={active.id}
                        onChange={(e) => select(e.target.value)}
                      >
                        {nodes.map((n) => (
                          <option key={n.id} value={n.id}>
                            {n.name} · {n.kind}
                          </option>
                        ))}
                      </select>
                      <h2>{active.name}</h2>
                      <small>{active.kind}</small>
                      {active.kind !== 'Document' && (
                        <button
                          className="textlink"
                          onClick={() => filter({ entity_id: active.id })}
                        >
                          {t('Expand related entities', 'संबंधित इकाइयाँ देखें')}
                        </button>
                      )}
                      {links.map((e) => (
                        <article key={[e.source, e.kind, e.target].join(':')}>
                          <button
                            className="textlink"
                            onClick={() => select(e.source)}
                          >
                            {byId.get(e.source).name}
                          </button>{' '}
                          <small>{e.kind.replaceAll('_', ' ')}</small>{' '}
                          <button
                            className="textlink"
                            onClick={() => select(e.target)}
                          >
                            {byId.get(e.target).name}
                          </button>
                          {e.evidence.map((s, i) => (
                            <div key={i}>
                              <blockquote>{s.quote}</blockquote>
                              <Link
                                className="textlink"
                                to={
                                  '/documents/' +
                                  s.document_id +
                                  '?page=' +
                                  s.page_number
                                }
                              >
                                {s.filename} · {t('Page', 'पृष्ठ')}{' '}
                                {s.page_number}
                              </Link>
                            </div>
                          ))}
                        </article>
                      ))}
                    </section>
                  </div>
                  {params.offset > 0 && (
                    <button
                      className="textlink"
                      onClick={() =>
                        filter({ ...params, offset: params.offset - 60 })
                      }
                    >
                      Previous
                    </button>
                  )}
                  {data.more && (
                    <button
                      className="textlink"
                      onClick={() =>
                        filter({ ...params, offset: (params.offset || 0) + 60 })
                      }
                    >
                      Next
                    </button>
                  )}
                </>
              )}
            </>
          )}
        </>
      )}
    </main>
  )
}
