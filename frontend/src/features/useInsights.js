import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { useAuth } from './auth'

export function useInsights() {
  const { user } = useAuth()
  const [state, set] = useState({})
  const [revision, refresh] = useState(0)
  useEffect(() => {
    if (!user) return
    let timer
    const controller = new AbortController()
    async function load() {
      try {
        const { data } = await api.get('/analytics', {
          signal: controller.signal,
        })
        if (controller.signal.aborted) return
        set({ data })
        if (data.jobs.some((j) => ['running', 'pending'].includes(j.status)))
          timer = setTimeout(load, 4000)
      } catch {
        if (!controller.signal.aborted) set({ error: true })
      }
    }
    load()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [user, revision])
  return { ...state, retry: () => refresh((x) => x + 1) }
}
