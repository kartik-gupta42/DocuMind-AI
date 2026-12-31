import { useEffect, useState } from 'react'
import { checkHealth } from '../api/client'

export default function Connection() {
  const [online, setOnline] = useState(null)
  useEffect(() => {
    const controller = new AbortController()
    function check() {
      checkHealth(controller.signal).then(setOnline).catch(() => {
        if (!controller.signal.aborted) setOnline(false)
      })
    }
    check()
    const timer = setInterval(check, 15000)
    return () => {
      clearInterval(timer)
      controller.abort()
    }
  }, [])

  return (
    <span role="status" className="flex items-center gap-2 text-xs font-medium text-muted">
      <span className={`size-2 rounded-full ${online === null ? 'bg-gray-400' : online ? 'bg-emerald-500' : 'bg-orange-500'}`} />
      {online === null ? 'Checking API' : online ? 'API connected' : 'API offline'}
    </span>
  )
}
