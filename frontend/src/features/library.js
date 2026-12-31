import { useState, useEffect } from 'react'
import {
  listDocuments,
  documentError,
  documentInfo,
  original,
} from '../api/documents'
import { openPdf, readPages } from './read'
import { useAuth } from './auth'

export function useLibrary(params = {}, revision = 0) {
  const { user, refresh } = useAuth()
  const key = JSON.stringify(params)
  const [state, setState] = useState({})
  const [retry, setRetry] = useState(0)
  const id = user?.id
  const version = [id, key, revision, retry].join(':')
  useEffect(() => {
    if (!id) return
    const controller = new AbortController()
    let timer
    function load() {
      listDocuments(JSON.parse(key), controller.signal)
        .then((data) => {
          if (controller.signal.aborted) return
          setState({ data, version })
          if (
            data.items.some((item) =>
              ['pending', 'processing'].includes(item.status),
            )
          )
            timer = setTimeout(load, 5000)
        })
        .catch((error) => {
          if (controller.signal.aborted) return
          if (error.response?.status === 401) refresh()
          setState({ error: documentError(error), version })
        })
    }
    timer = setTimeout(load, JSON.parse(key).search ? 230 : 0)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [id, version, key, refresh])
  return {
    ...(state.version === version ? state : {}),
    loading: !!id && state.version !== version,
    retry: () => setRetry((n) => n + 1),
  }
}

async function previewData(file, type) {
  if (type !== 'PDF') return { pages: await readPages(file, type) }
  const task = await openPdf(file)
  try {
    return { pageCount: (await task.promise).numPages }
  } finally {
    await task.destroy()
  }
}

export function usePreview(id) {
  const { refresh } = useAuth()
  const [state, setState] = useState({})
  const [retry, setRetry] = useState(0)
  const key = id + ':' + retry
  useEffect(() => {
    const controller = new AbortController()
    const signal = controller.signal
    async function open() {
      const info = await documentInfo(id, signal)
      try {
        const file = await original(info.id, signal)
        const preview = await previewData(file, info.type)
        if (!signal.aborted)
          setState({ key, doc: { ...info, file, ...preview } })
      } catch (error) {
        if (!signal.aborted) {
          if (error.response?.status === 401) refresh()
          setState({ key, doc: info, previewError: true })
        }
      }
    }
    open().catch((error) => {
      if (signal.aborted) return
      if (error.response?.status === 401) refresh()
      setState({ error: documentError(error), key })
    })
    return () => controller.abort()
  }, [key, id, refresh])
  return {
    ...(state.key === key ? state : {}),
    retry: () => setRetry((n) => n + 1),
  }
}
