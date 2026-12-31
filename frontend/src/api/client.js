import axios from 'axios'

export const api = axios.create({ baseURL: '/api/v1', timeout: 7000 })

export async function checkHealth(signal) {
  const { data } = await api.get('/health', { signal })
  return data.status === 'ok'
}

export async function getStats(text) {
  const { data } = await api.post('/text/stats', { text })
  if (![data.words, data.characters, data.paragraphs].every(Number.isInteger)) {
    throw new Error('Invalid response')
  }
  return data
}
