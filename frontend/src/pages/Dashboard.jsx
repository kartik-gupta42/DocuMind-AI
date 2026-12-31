import { Link } from 'react-router-dom'
import {
  ArrowRight,
  ArrowUpRight,
  Files,
  FileCheck2,
  Search,
  Layers,
  Sparkles,
  MessagesSquare,
  Columns2,
  Network,
  ScanText,
} from 'lucide-react'
import { Action, AddFiles, Empty, FileRows } from '../components/UI'
import { useInsights } from '../features/useInsights'
import { Insights } from '../components/Insights'
import { useAuth } from '../features/auth'
import { useLibrary } from '../features/library'

const actions = [
  ['/search', Search, 'Search documents', 'clay'],
  ['/compare', Columns2, 'Compare files', 'blue'],
  ['/graph', Network, 'Explore connections', 'teal'],
  ['/inspector', ScanText, 'Inspect text', 'orange'],
]

export default function Dashboard() {
  const stats = useInsights()
  const { data, loading, error, retry } = useLibrary({ page_size: 4 })
  const docs = data?.items || []
  const { user } = useAuth()
  const metrics = [
    ['Documents', data?.total ?? '—', Files, 'clay'],
    ['Files ready', data?.ready ?? '—', FileCheck2, 'teal'],
    [
      'File types',
      data ? Object.keys(data.formats).length : '—',
      Layers,
      'blue',
    ],
    [
      'Searches',
      stats.data ? stats.data.usage.Search || 0 : '\u2014',
      Search,
      'orange',
    ],
  ]
  return (
    <main className="flow">
      <div className="hero">
        <div>
          <div className="eyebrow">
            <Sparkles />
            Document workspace
          </div>
          <h1>
            {user ? (
              <>
                Welcome, <span>{user.name}</span>
              </>
            ) : (
              <>
                Welcome to DocuMind<span> AI</span>
              </>
            )}
          </h1>
          <p>Organize, search and compare your documents in one place.</p>
          <div className="row">
            {user ? (
              <AddFiles />
            ) : (
              <Action to="/login">Log in to upload</Action>
            )}
            <Action secondary icon={MessagesSquare} to="/chat">
              AI assistant
            </Action>
          </div>
        </div>
        <img alt="" src="/library.svg" />
      </div>
      <div className="metrics">
        {metrics.map(([label, value, Icon, color]) => (
          <div className="panel metric" key={label}>
            <span className={'tile ' + color}>
              <Icon />
            </span>
            <div>
              <p>{label}</p>
              <strong>{value}</strong>
            </div>
          </div>
        ))}
      </div>
      <div className="columns">
        <section className="panel">
          <div className="row justify-between">
            <h2>Recent documents</h2>
            <Link to="/documents" className="textlink">
              View all <ArrowRight />
            </Link>
          </div>
          {loading ? (
            <p role="status">Loading your library…</p>
          ) : error ? (
            <>
              <p role="alert">{error}</p>
              <Action onClick={retry}>Retry</Action>
            </>
          ) : !user ? (
            <Empty
              title="Sign in to see your documents"
              detail="Save your files and access them next time."
            >
              <Link to="/register" className="textlink">
                Create an account <ArrowRight />
              </Link>
            </Empty>
          ) : docs.length ? (
            <div className="recent-table">
              <div className="row justify-between">
                <small>File &amp; upload date</small>
                <small>Processing status</small>
              </div>
              <FileRows items={docs.slice(0, 4)} />
            </div>
          ) : (
            <Empty detail="Your latest files will appear here.">
              <Link className="textlink" to="/upload">
                Add your first document <ArrowRight />
              </Link>
            </Empty>
          )}
        </section>
        <section className="panel">
          <h2>Quick actions</h2>
          {actions.map(([to, Icon, label, color]) => (
            <Link className="file-row" key={to} to={to}>
              <span className={'tile ' + color}>
                <Icon />
              </span>
              {label}
              <ArrowUpRight className="ml-auto" />
            </Link>
          ))}
        </section>
      </div>
      {stats.data && <Insights data={stats.data} />}
      {stats.error && (
        <button className="textlink" onClick={stats.retry}>
          Reload activity
        </button>
      )}
      {stats.data?.admin && <Action to="/admin">Manage accounts</Action>}
    </main>
  )
}
