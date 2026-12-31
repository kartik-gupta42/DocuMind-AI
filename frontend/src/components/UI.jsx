import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, FileText, FolderOpen, Upload, X } from 'lucide-react'
import { useWorkspace } from '../features/workspace'

export function Brand() {
  return (
    <Link to="/welcome" className="brand">
      <img src="/mark.svg" alt="" width="36" height="36" />
      DocuMind<span>AI</span>
    </Link>
  )
}
export function Action({
  to,
  icon: Icon,
  children,
  secondary = false,
  ...props
}) {
  const Tag = to ? Link : 'button'
  return (
    <Tag
      className={'btn ' + (secondary ? 'secondary' : '')}
      {...(to ? { to } : {})}
      {...props}
    >
      {Icon && <Icon />}
      {children}
    </Tag>
  )
}
export function AddFiles() {
  return (
    <Action icon={Upload} to="/upload">
      Upload documents
    </Action>
  )
}
export function Title({ title, intro, children }) {
  return (
    <div className="titlebar">
      <div>
        <h1>{title}</h1>
        {intro && <p>{intro}</p>}
      </div>
      {children}
    </div>
  )
}
export function Empty({
  icon: Icon = FolderOpen,
  title = 'No documents yet',
  detail = 'Add files to start exploring your workspace.',
  children,
}) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <Icon />
      </div>
      <h3>{title}</h3>
      <p>{detail}</p>
      {children}
    </div>
  )
}
export function Picker({
  label = 'Document',
  value,
  onChange,
  all = false,
  exclude,
}) {
  const { docs } = useWorkspace()
  return (
    <label>
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{all ? 'All documents' : 'Select a document'}</option>
        {docs
          .filter((d) => d.id !== exclude)
          .map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
      </select>
    </label>
  )
}
export function FileRows({ items }) {
  return (
    <div>
      {items.map((d) => (
        <Link key={d.id} className="file-row" to={'/documents/' + d.id}>
          <span className="tile">
            <FileText />
          </span>
          <span className="grow min-w-0">
            <strong className="block truncate">{d.name}</strong>
            <small>
              {d.type} · {d.size} ·{' '}
              {new Date(d.created_at).toLocaleDateString()}
            </small>
          </span>
          <span className={'status ' + d.status}>{d.status}</span>
          <ArrowUpRight />
        </Link>
      ))}
    </div>
  )
}
export function Modal({ title, close, children }) {
  const ref = useRef(null)
  useEffect(() => {
    const dialog = ref.current
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog ref={ref} aria-label={title} onCancel={close}>
      <div className="row justify-between">
        <h2>{title}</h2>
        <button aria-label="Close" className="icon" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  )
}
