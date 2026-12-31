import { useEffect, useState } from 'react'
import {
  NavLink,
  Link,
  Outlet,
  useLocation,
  useNavigate,
} from 'react-router-dom'
import {
  LayoutDashboard,
  Files,
  CloudUpload,
  Search,
  MessagesSquare,
  ChartNoAxesCombined,
  Network,
  Columns2,
  Settings,
  Moon,
  Sun,
  ScanText,
  Menu,
  PanelLeft,
  ChevronRight,
  FileChartColumn,
  UserRound,
} from 'lucide-react'
import Connection from './Connection'
import { Brand, Modal } from './UI'
import { useWorkspace } from '../features/workspace'
import { useAuth } from '../features/auth'

const groups = [
  [
    'Workspace',
    [
      ['/', 'Dashboard', LayoutDashboard],
      ['/documents', 'My documents', Files],
      ['/upload', 'Upload', CloudUpload],
    ],
  ],
  [
    'Intelligence',
    [
      ['/chat', 'AI assistant', MessagesSquare],
      ['/search', 'Semantic search', Search],
      ['/analysis', 'Document analysis', FileChartColumn],
      ['/compare', 'Compare', Columns2],
      ['/graph', 'Knowledge graph', Network],
    ],
  ],
  [
    'Insights',
    [
      ['/analytics', 'Analytics', ChartNoAxesCombined],
      ['/inspector', 'Text inspector', ScanText],
    ],
  ],
]
function Navigation({ close }) {
  const { user } = useAuth()
  return (
    <nav
      aria-label="Workspace"
      onClick={(e) => {
        if (e.target.closest('a')) close()
      }}
    >
      {groups.map(([name, items]) => (
        <section key={name}>
          <h2>{name}</h2>
          {items.map(([to, label, Icon]) => (
            <NavLink key={to} to={user && to === '/' ? '/dashboard' : to}>
              <Icon />
              {label}
            </NavLink>
          ))}
        </section>
      ))}
      <section className="mt-auto">
        <NavLink to="/settings">
          <Settings />
          Settings
        </NavLink>
      </section>
      <Link to={user ? '/profile' : '/login'} className="account">
        <span className="tile">
          <UserRound />
        </span>
        <span className="min-w-0 truncate">
          {user?.name || 'Guest workspace'}
          <small className="block">
            {user ? 'Your profile' : 'Log in or register'}
          </small>
        </span>
        <ChevronRight className="ml-auto" />
      </Link>
    </nav>
  )
}
export default function Shell() {
  const [mobile, setMobile] = useState(false)
  const [collapsed, setCollapsed] = useState(false)
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const { dark, theme } = useWorkspace()
  const { user } = useAuth()
  const label =
    groups.flatMap((g) => g[1]).find((item) => item[0] === pathname)?.[1] ||
    {
      '/settings': 'Settings',
      '/dashboard': 'Dashboard',
      '/profile': 'Profile',
      '/admin': 'Administration',
    }[pathname] ||
    'Document details'
  useEffect(() => {
    function shortcut(e) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        if (!document.querySelector('dialog[open]')) navigate('/search')
      }
    }
    window.addEventListener('keydown', shortcut)
    return () => window.removeEventListener('keydown', shortcut)
  }, [navigate])
  return (
    <div className={'shell ' + (collapsed ? 'collapsed' : '')}>
      <aside>
        <Brand />
        <Navigation close={() => setMobile(false)} />
      </aside>
      {mobile && (
        <Modal title="DocuMind AI" close={() => setMobile(false)}>
          <Navigation close={() => setMobile(false)} />
        </Modal>
      )}
      <div className="min-w-0">
        <header className="top">
          <button
            className="icon mobile"
            aria-label="Open navigation"
            onClick={() => setMobile(true)}
          >
            <Menu />
          </button>
          <button
            className="icon desktop"
            aria-label="Toggle sidebar"
            aria-expanded={!collapsed}
            onClick={() => setCollapsed(!collapsed)}
          >
            <PanelLeft />
          </button>
          <strong className="crumb">{label}</strong>
          <Link
            to="/search"
            aria-label="Search documents"
            className="global-search"
          >
            <Search />
            <span>Search documents…</span>
            <kbd>Ctrl K</kbd>
          </Link>
          <div className="desktop">
            {pathname !== '/settings' && <Connection />}
          </div>
          <Link
            aria-label={user ? 'Open profile' : 'Log in'}
            className={user ? 'icon profile-direct' : 'icon'}
            to={user ? '/profile' : '/login'}
          >
            <UserRound />
          </Link>
          {user && (
            <details className="profile-menu">
              <summary aria-label="Account menu">
                {user.name.slice(0, 1).toUpperCase()}
              </summary>
              <div
                className="panel flow"
                onClick={(e) => {
                  if (e.target.closest('a'))
                    e.currentTarget.parentElement.open = false
                }}
              >
                <strong>{user.name}</strong>
                <Link to="/profile">Manage profile</Link>
                <Link to="/settings">Preferences</Link>
                <Link to="/analytics">Storage &amp; usage</Link>
              </div>
            </details>
          )}
          <button
            className="icon"
            aria-label={dark ? 'Use light mode' : 'Use dark mode'}
            onClick={() => theme(!dark)}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
        </header>
        <div className="content">
          <Outlet />
        </div>
      </div>
    </div>
  )
}
