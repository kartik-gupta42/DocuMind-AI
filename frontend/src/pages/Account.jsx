import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  Eye,
  EyeOff,
  ScanText,
  Search,
  Network,
  KeyRound,
  LogOut,
  ShieldCheck,
  UserRound,
} from 'lucide-react'
import { Action, Brand, Title } from '../components/UI'
import {
  authRequest,
  authError,
  passwordError,
  useAuth,
} from '../features/auth'
import { useWorkspace } from '../features/workspace'

function Password({ label = 'Password', name = 'password', current = false }) {
  const [show, setShow] = useState(false)
  return (
    <div className="secret">
      <label>
        {label}
        <input
          name={name}
          required
          type={show ? 'text' : 'password'}
          autoComplete={current ? 'current-password' : 'new-password'}
          placeholder={current ? 'Enter your password' : '12–128 characters'}
        />
      </label>
      <button
        type="button"
        className="icon"
        aria-label={(show ? 'Hide ' : 'Show ') + label}
        aria-pressed={show}
        onClick={() => setShow(!show)}
      >
        {show ? <EyeOff /> : <Eye />}
      </button>
    </div>
  )
}
function Details({ user }) {
  return (
    <>
      <label>
        Full name
        <input
          name="name"
          autoComplete="name"
          required
          maxLength={150}
          defaultValue={user?.name}
          placeholder="Your name"
        />
      </label>
      <label>
        Email
        <input
          name="email"
          type="email"
          required
          autoComplete="email"
          maxLength={320}
          defaultValue={user?.email}
          placeholder="name@example.com"
        />
      </label>
    </>
  )
}

export function Account({ register = false }) {
  const { user, update } = useAuth()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const navigate = useNavigate()
  if (user) return <Navigate to="/dashboard" replace />
  async function submit(event) {
    event.preventDefault()
    const data = Object.fromEntries(new FormData(event.currentTarget))
    if (!register) data.remember = data.remember === 'on'
    if (register) {
      const problem = !data.name.trim()
        ? 'Enter your full name.'
        : passwordError(data.password, data.confirm_password)
      if (problem) {
        setError(problem)
        return
      }
    }
    setBusy(true)
    setError('')
    try {
      const response = await authRequest(register ? 'register' : 'login', data)
      update(response.data)
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(authError(err, !register))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="entry">
      <main className="access-layout">
        <section className="access-art">
          <Brand />
          <div>
            <h2>
              Find the story
              <br />
              in <em>your documents.</em>
            </h2>
            <p>Read, search and connect your files in English and Hindi.</p>
          </div>
          <img src="/stack.svg" alt="" />
          <div className="perks">
            {[
              [ScanText, 'Read scans', 'Extract text'],
              [Search, 'Ask questions', 'Check sources'],
              [Network, 'Find links', 'Explore entities'],
            ].map(([Icon, title, note]) => (
              <div key={title}>
                <Icon />
                <strong>{title}</strong>
                <small>{note}</small>
              </div>
            ))}
          </div>
        </section>
        <div className="entry-right">
          <div className="mini-brand">
            <Brand />
          </div>
          <form className="panel auth flow" onSubmit={submit}>
            <div>
              <h1>{register ? 'Create an account' : 'Welcome back'}</h1>
              <p className="mt-2">
                {register
                  ? 'Set up your DocuMind profile.'
                  : 'Log in to your DocuMind account.'}
              </p>
            </div>
            <fieldset disabled={busy} className="flow">
              {register ? (
                <Details />
              ) : (
                <label>
                  Email
                  <input
                    name="email"
                    autoComplete="username"
                    type="email"
                    required
                    maxLength={320}
                    placeholder="name@example.com"
                  />
                </label>
              )}
              <Password current={!register} />
              {register && (
                <Password label="Confirm password" name="confirm_password" />
              )}
              {!register && (
                <div className="row remember">
                  <label>
                    <input type="checkbox" name="remember" />
                    Remember me
                  </label>
                  <details>
                    <summary>Forgot password?</summary>
                    <p>
                      On this computer, ask the local operator to run{' '}
                      <code>
                        .\.venv\Scripts\python.exe -m app.core.recover
                      </code>{' '}
                      from the backend folder. The password prompt is hidden.
                      This signs out previous sessions.
                    </p>
                  </details>
                </div>
              )}
              {error && <p role="alert">{error}</p>}
              <Action type="submit">
                {busy ? 'Please wait…' : register ? 'Create account' : 'Log in'}{' '}
                <ArrowRight />
              </Action>
            </fieldset>
            <Link className="textlink" to={register ? '/login' : '/register'}>
              {register ? 'Already registered? Log in' : 'Create an account'}
            </Link>
            <Link className="guest-link" to="/">
              Continue as guest <ArrowRight />
            </Link>
          </form>
        </div>
      </main>
    </div>
  )
}

export function Profile() {
  const { user, update } = useAuth()
  const { notify } = useWorkspace()
  const navigate = useNavigate()
  const [busy, setBusy] = useState('')
  const [failure, setFailure] = useState({})
  async function submit(event, action) {
    event.preventDefault()
    const form = event.currentTarget
    const data = Object.fromEntries(new FormData(form))
    const message =
      action === 'password'
        ? data.current_password === data.password
          ? 'Choose a different password.'
          : passwordError(data.password, data.confirm_password)
        : action === 'me' && !data.name.trim()
          ? 'Enter a full name.'
          : ''
    if (message) {
      setFailure({ [action]: message })
      return
    }
    setBusy(action)
    setFailure({})
    try {
      const response = await authRequest(action, data)
      if (action === 'logout') {
        update(null)
        navigate('/login', { replace: true })
        return
      }
      form.reset()
      update(response.data)
      notify(
        action === 'me'
          ? 'Profile saved'
          : 'Password changed. Other sessions signed out.',
      )
    } catch (err) {
      if (err.response?.status === 401) {
        update(null)
        return
      }
      setFailure({ [action]: authError(err) })
    } finally {
      setBusy('')
    }
  }
  return (
    <main className="flow">
      <Title
        title="Your profile"
        intro="Manage your account and sign-in details."
      >
        <form onSubmit={(e) => submit(e, 'logout')}>
          <Action disabled={!!busy} secondary icon={LogOut}>
            {busy === 'logout' ? 'Logging out…' : 'Log out'}
          </Action>
        </form>
      </Title>
      {failure.logout && <p role="alert">{failure.logout}</p>}
      <div className="panel row">
        <span className="tile">
          <UserRound />
        </span>
        <div className="min-w-0">
          <h2>{user.name}</h2>
          <p>{user.email}</p>
          <details>
            <summary>Account ID</summary>
            <code>{user.id}</code>
          </details>
        </div>
        <small className="ml-auto">
          Member since {new Date(user.created_at).toLocaleDateString()}
        </small>
      </div>
      <div className="pair">
        <form
          key={user.name + user.email}
          className="panel flow"
          onSubmit={(e) => submit(e, 'me')}
        >
          <h2 className="heading">
            <ShieldCheck />
            Account details
          </h2>
          <fieldset disabled={!!busy} className="flow">
            <Details user={user} />
            <Password
              name="current_password"
              label="Current password"
              current
            />
            <small>
              Confirm with your password. Changing your email signs out other
              sessions.
            </small>
            {failure.me && <p role="alert">{failure.me}</p>}
            <Action>{busy === 'me' ? 'Saving…' : 'Save changes'}</Action>
          </fieldset>
        </form>
        <form className="panel flow" onSubmit={(e) => submit(e, 'password')}>
          <h2 className="heading">
            <KeyRound />
            Change password
          </h2>
          <fieldset disabled={!!busy} className="flow">
            <Password
              name="current_password"
              label="Current password"
              current
            />
            <Password label="New password" />
            <Password label="Confirm new password" name="confirm_password" />
            <small>
              Use 12–128 characters. Other sessions will be signed out.
            </small>
            {failure.password && <p role="alert">{failure.password}</p>}
            <Action>
              {busy === 'password' ? 'Updating…' : 'Update password'}
            </Action>
          </fieldset>
        </form>
      </div>
    </main>
  )
}
