import { lazy, Suspense, useEffect, useState, useRef } from 'react'
import {
  BrowserRouter,
  Routes,
  Route,
  Navigate,
  useLocation,
} from 'react-router-dom'
import { CheckCircle2, CircleAlert } from 'lucide-react'
import { Workspace } from './features/workspace'
import Shell from './components/Shell'
import DocumentTools from './components/DocumentTools'
import { Landing, Settings } from './pages/Public'
import { Account, Profile } from './pages/Account'
import AuthProvider from './features/AuthProvider'
import { useAuth } from './features/auth'
import Admin from './pages/Admin'
import Dashboard from './pages/Dashboard'
import { Library, UploadPage, Details } from './pages/Documents'
import SearchPage from './pages/Search'
import Chat from './pages/Chat'
import { Analysis, Compare } from './pages/Tools'
import Inspector from './pages/Inspector'
import './App.css'
import './editorial.css'

const Graph = lazy(() => import('./pages/Graph'))
const Analytics = lazy(() => import('./pages/Analytics'))

function Protected() {
  const { user, unavailable, refresh } = useAuth()
  if (unavailable)
    return (
      <main className="panel flow">
        <h1>Account service unavailable</h1>
        <button className="btn" onClick={refresh}>
          Try again
        </button>
      </main>
    )
  return user ? <Shell /> : <Navigate to="/login" replace />
}

function SessionWorkspace() {
  const { user, loading } = useAuth()
  if (loading)
    return (
      <div className="grid min-h-screen place-content-center" role="status">
        Checking session…
      </div>
    )
  return <Application key={user?.id || 'guest'} />
}

function Application() {
  const [dark, setDark] = useState(
    () => localStorage.getItem('theme') === 'dark',
  )
  const [searches, setSearches] = useState(0)
  const [draft, setDraft] = useState(null)
  const [toast, setToast] = useState('')
  const timer = useRef()
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
    const title = pathname.startsWith('/documents/')
      ? 'Document details'
      : document.querySelector('.crumb')?.textContent ||
        document.querySelector('h1')?.textContent ||
        'Workspace'
    document.title = title + ' · DocuMind AI'
  }, [pathname])
  function notify(message, failed = false) {
    setToast({ message, failed })
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setToast(''), 3500)
  }
  function theme(value) {
    localStorage.setItem('theme', value ? 'dark' : 'light')
    setDark(value)
  }
  return (
    <Workspace.Provider
      value={{
        dark,
        theme,
        searches,
        setSearches,
        notify,
        draft,
        setDraft,
      }}
    >
      <div data-theme={dark ? 'dark' : 'light'} className="app">
        <Routes>
          <Route path="/welcome" element={<Landing />} />
          <Route path="/login" element={<Account key="login" />} />
          <Route
            path="/register"
            element={<Account key="register" register />}
          />
          <Route element={<Protected />}>
            <Route path="dashboard" element={<Dashboard />} />
            <Route path="admin" element={<Admin />} />
            <Route path="profile" element={<Profile />} />
            <Route path="documents" element={<Library />} />
            <Route path="documents/:id" element={<Details />} />
            <Route path="upload" element={<UploadPage />} />
          </Route>
          <Route element={<Shell />}>
            <Route index element={<Dashboard />} />
            <Route path="search" element={<SearchPage />} />
            <Route path="chat" element={<Chat />} />
            <Route
              path="graph"
              element={
                <Suspense fallback={<p>Loading graph...</p>}>
                  <Graph />
                </Suspense>
              }
            />
            <Route element={<DocumentTools />}>
              <Route path="analysis" element={<Analysis />} />
              <Route path="compare" element={<Compare />} />
            </Route>
            <Route
              path="analytics"
              element={
                <Suspense fallback={<p role="status">Loading charts…</p>}>
                  <Analytics />
                </Suspense>
              }
            />
            <Route path="settings" element={<Settings />} />
            <Route path="inspector" element={<Inspector />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        {toast && (
          <div className="toast" role="status">
            {toast.failed ? (
              <CircleAlert className="warning" />
            ) : (
              <CheckCircle2 />
            )}
            {toast.message}
          </div>
        )}
      </div>
    </Workspace.Provider>
  )
}
export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <SessionWorkspace />
      </AuthProvider>
    </BrowserRouter>
  )
}
