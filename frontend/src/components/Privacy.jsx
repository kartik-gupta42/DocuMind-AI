import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ShieldCheck, History, Download } from 'lucide-react'
import { api } from '../api/client'
import { uploadDocument, documentError } from '../api/documents'

export default function Privacy({ id, ready }) {
  const [state, set] = useState({})
  const [progress, update] = useState(null)
  const [message, warn] = useState('')
  const [reload, retry] = useState(0)
  const navigate = useNavigate()
  const root = '/documents/' + id
  useEffect(() => {
    const controller = new AbortController()
    const get = (path) =>
      api.get(root + path, { signal: controller.signal }).then((r) => r.data)
    Promise.all([get('/versions'), ready ? get('/information') : null])
      .then(([versions, info]) => set({ versions, info }))
      .catch(() => {
        if (!controller.signal.aborted) set({ error: true })
      })
    return () => controller.abort()
  }, [root, ready, reload])
  async function revision(event) {
    const f = event.target.files[0]
    if (!f) return
    event.target.value = ''
    update(0)
    warn('')
    try {
      const result = await uploadDocument(f, undefined, update, id)
      navigate('/documents/' + result.id)
    } catch (e) {
      warn(documentError(e))
    } finally {
      update(null)
    }
  }
  return (
    <section className="panel flow safeguards">
      {state.error ? (
        <button className="textlink" onClick={() => retry((x) => x + 1)}>
          Retry document tools
        </button>
      ) : !state.versions ? (
        <p role="status">Checking versions…</p>
      ) : (
        <>
          <details>
            <summary>
              <History />
              Version history ({state.versions.length})
            </summary>
            {state.versions.map((d) => (
              <Link key={d.id} className="file-row" to={'/documents/' + d.id}>
                {d.name} · {new Date(d.uploaded).toLocaleString()}{' '}
                {id === d.id ? ' · Current view' : ''}
              </Link>
            ))}
            <label>
              Upload a new version
              <input
                type="file"
                accept=".pdf,.docx,.png,.jpg,.jpeg"
                disabled={progress !== null}
                onChange={revision}
              />
            </label>
            {progress !== null && <progress value={progress} max="100" />}
            {message && <p role="alert">{message}</p>}
          </details>
          {state.info && (
            <details>
              <summary>
                <ShieldCheck />
                Privacy &amp; exports
              </summary>
              <p>
                Text language ·{' '}
                {{ hi: 'Hindi', en: 'English', mixed: 'English and Hindi' }[
                  state.info.language
                ] || 'Undetermined'}
              </p>
              {state.info.findings.map((f) => (
                <p key={f.page}>
                  Page {f.page} ·{' '}
                  {Object.entries(f.counts)
                    .map(([k, v]) => k + ' ' + v)
                    .join(', ') || 'No personal details detected'}
                </p>
              ))}
              <p>
                Review before sharing. Automated masking may miss sensitive
                information. Only the redacted text download hides detected
                details. Original files stay unchanged.
              </p>
              <div className="row flex-wrap">
                <a className="btn" href={'/api/v1' + root + '/export'} download>
                  <Download />
                  Redacted text · JSON
                </a>
                <a
                  className="textlink"
                  href={'/api/v1' + root + '/export?redact=false'}
                  download
                >
                  Full text, entities &amp; tables · JSON
                </a>
              </div>
            </details>
          )}
        </>
      )}
    </section>
  )
}
