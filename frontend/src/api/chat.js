import { api } from './client'

const root = '/conversations'
const headers = { 'X-DocuMind-CSRF': '1' }

export async function conversations() {
  const first = (await api.get(root)).data
  let more = first.more
  while (more) {
    const next = (
      await api.get(root, { params: { offset: first.items.length } })
    ).data
    first.items.push(...next.items)
    more = next.more
  }
  return first
}
export const createChat = async (title) =>
  (await api.post(root, { title }, { headers })).data
export const renameChat = (id, title) =>
  api.patch(root + '/' + id, { title }, { headers })
export const deleteChat = (id, clear) =>
  api.delete(root + '/' + id + (clear ? '/messages' : ''), { headers })
export const historyFor = async (id) =>
  (await api.get(root + '/' + id + '/messages')).data
export const suggestions = async (id) =>
  (
    await api.get(root + '/suggestions', {
      params: { document_id: id || undefined },
    })
  ).data

export async function generate(id, body, signal, update) {
  const response = await fetch('/api/v1' + root + '/' + id + '/messages', {
    method: 'POST',
    headers: { ...headers, 'Content-Type': 'application/json' },
    credentials: 'same-origin',
    body: JSON.stringify(body),
    signal,
  })
  if (!response.ok) throw new Error(String(response.status))
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) throw new Error('interrupted')
      buffer += value
      const lines = buffer.split('\n')
      buffer = lines.pop()
      for (const line of lines) {
        const { event, data } = JSON.parse(line)
        if (event === 'error') throw new Error(data)
        if (event === 'done') return data
        update(event, data)
      }
    }
  } finally {
    await reader.cancel().catch(() => {})
  }
}
