import { useState, useCallback, useRef, useEffect } from 'react'
import { Auth, authRequest } from './auth'

export default function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [unavailable, setUnavailable] = useState(false)
  const channel = useRef(null)
  const epoch = useRef(0)
  const refresh = useCallback(async () => {
    const id = ++epoch.current
    try {
      const { data } = await authRequest('session')
      if (id === epoch.current) {
        setUser(data)
        setUnavailable(false)
      }
    } catch (error) {
      if (id === epoch.current) {
        setUnavailable(error.response?.status !== 401)
        setUser(null)
      }
    } finally {
      if (id === epoch.current) setLoading(false)
    }
  }, [])
  useEffect(() => {
    const tab = new BroadcastChannel('documind-session')
    channel.current = tab
    tab.onmessage = refresh
    const controller = new AbortController()
    const start = setTimeout(refresh, 0)
    function check() {
      if (document.visibilityState === 'visible') refresh()
    }
    document.addEventListener('visibilitychange', check, {
      signal: controller.signal,
    })
    return () => {
      clearTimeout(start)
      controller.abort()
      tab.close()
    }
  }, [refresh])
  useEffect(() => {
    if (!user) return
    const timer = setTimeout(
      refresh,
      Math.max(1000, Date.parse(user.expires_at) - Date.now() + 500),
    )
    return () => clearTimeout(timer)
  }, [user, refresh])
  function update(next) {
    epoch.current++
    setUser(next)
    setLoading(false)
    setUnavailable(false)
    channel.current?.postMessage('changed')
  }
  return (
    <Auth.Provider value={{ user, loading, unavailable, update, refresh }}>
      {children}
    </Auth.Provider>
  )
}
