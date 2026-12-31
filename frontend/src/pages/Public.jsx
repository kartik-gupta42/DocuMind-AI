import { Link } from 'react-router-dom'
import {
  ArrowRight,
  Files,
  ScanSearch,
  Columns2,
  Moon,
  Sun,
  ExternalLink,
  Trash2,
} from 'lucide-react'
import { useState } from 'react'
import { useWorkspace } from '../features/workspace'
import { Brand, Action, Title, Modal } from '../components/UI'
import Connection from '../components/Connection'

import { useAuth } from '../features/auth'
function PublicHeader() {
  const { user } = useAuth()
  return (
    <header className="public-nav row">
      <Brand />
      <Link className="textlink ml-auto" to={user ? '/profile' : '/login'}>
        {user ? 'Profile' : 'Log in'}
      </Link>
      <Action to="/">Workspace</Action>
    </header>
  )
}
export function Landing() {
  return (
    <div className="public">
      <PublicHeader />
      <main className="flow">
        <div className="hero">
          <div>
            <div className="eyebrow">DocuMind AI</div>
            <h1>
              Find the details
              <br />
              that <span>matter.</span>
            </h1>
            <p>
              Sign in to save, preview and compare documents in your private
              library.
            </p>
            <div className="row">
              <Action to="/">
                Open workspace <ArrowRight />
              </Action>
              <Action secondary to="/inspector">
                Try text inspector
              </Action>
            </div>
          </div>
          <img alt="" src="/stack.svg" />
        </div>
        <div className="cards">
          {[
            [
              Files,
              'Document library',
              'Preview PDFs, Word documents and images.',
              '/upload',
            ],
            [
              ScanSearch,
              'Hybrid search',
              'Find matching passages in English or Hindi.',
              '/search',
            ],
            [
              Columns2,
              'Side-by-side comparison',
              'See which words changed between two versions.',
              '/compare',
            ],
          ].map(([Icon, name, desc, to]) => (
            <Link to={to} className="panel flow" key={name}>
              <span className="tile">
                <Icon />
              </span>
              <h2>{name}</h2>
              <p>{desc}</p>
            </Link>
          ))}
        </div>
      </main>
    </div>
  )
}
export function Settings() {
  const { dark, theme, setSearches, searches, notify } = useWorkspace()
  const [confirm, setConfirm] = useState(false)
  return (
    <main className="flow">
      <Title title="Settings" intro="Manage preferences for this browser." />
      <section className="panel flow">
        <h2>Appearance</h2>
        <div className="row">
          {[false, true].map((v) => (
            <Action
              key={String(v)}
              secondary={dark !== v}
              aria-pressed={dark === v}
              icon={v ? Moon : Sun}
              onClick={() => theme(v)}
            >
              {v ? 'Dark' : 'Light'}
            </Action>
          ))}
        </div>
      </section>
      <section className="panel flow">
        <h2>Services</h2>
        <Connection />
        <p>
          Local OCR, keyword and multilingual semantic search are supported. The assistant uses your configured provider to answer with page references.
        </p>
        <a
          className="textlink"
          href="/api/docs"
          target="_blank"
          rel="noreferrer"
        >
          API documentation <ExternalLink />
        </a>
      </section>
      <section className="panel flow">
        <h2>Local session</h2>
        <p>
          Reset the search count for this tab. Your saved documents and theme
          stay unchanged.
        </p>
        <Action
          secondary
          icon={Trash2}
          disabled={!searches}
          onClick={() => setConfirm(true)}
        >
          Clear session
        </Action>
      </section>
      {confirm && (
        <Modal title="Clear this session?" close={() => setConfirm(false)}>
          <p>Reset this tab’s search count? This does not delete documents.</p>
          <Action
            onClick={() => {
              setSearches(0)
              setConfirm(false)
              notify('Session cleared')
            }}
          >
            Confirm clear
          </Action>
        </Modal>
      )}
    </main>
  )
}
