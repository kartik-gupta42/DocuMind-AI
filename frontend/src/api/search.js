import { api } from './client'
export async function search(body, signal) {
  const { data } = await api.post('/search', body, {
    signal,
    timeout: 90000,
    headers: { 'X-DocuMind-CSRF': '1' },
  })
  return data
}
