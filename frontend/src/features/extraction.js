import { useEffect, useState } from 'react'
import { getExtraction, retryExtraction, documentError } from '../api/documents'
import { useAuth } from '../features/auth'
export function useExtraction(id) {
  const { refresh } = useAuth()
  const [state, setState] = useState({})
  const [version, setVersion] = useState(0)
  useEffect(() => {
    if (!id) return
    const controller = new AbortController()
    let timer
    async function load() {
      try {
        const result = await getExtraction(id, controller.signal)
        if (controller.signal.aborted) return
        setState({ id, result })
        if (['pending', 'processing'].includes(result.status))
          timer = setTimeout(load, 3000)
      } catch (e) {
        if (controller.signal.aborted) return
        if (e.response?.status === 401) refresh()
        setState({ id, error: documentError(e) })
      }
    }
    load()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [id, version, refresh])
  async function retry() {
    setState({ id, busy: true })
    try {
      if (state.result?.status === 'failed') await retryExtraction(id)
      setVersion((n) => n + 1)
    } catch (e) {
      setState({
        id,
        error:
          e.response?.status === 409
            ? 'Processing status changed. Refresh to view the latest result.'
            : documentError(e),
      })
    }
  }
  return { ...(state.id === id ? state : {}), retry }
}
