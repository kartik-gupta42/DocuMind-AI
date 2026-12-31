import { api } from './client'
import { sizeLabel } from '../features/workspace'

const root = '/documents'
const writeHeaders = { 'X-DocuMind-CSRF': '1' }
export const formatsByMime = {
  'application/pdf': 'PDF',
  'image/jpeg': 'JPG',
  'image/png': 'PNG',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document':
    'DOCX',
}
function normalize(row) {
  return {
    ...row,
    name: row.filename,
    size: sizeLabel(row.size_bytes),
    type: formatsByMime[row.media_type],
  }
}
export async function listDocuments(params, signal) {
  const { data } = await api.get(root, { params, signal })
  return { ...data, items: data.items.map(normalize) }
}
export async function documentInfo(id, signal) {
  const { data } = await api.get(root + '/' + encodeURIComponent(id), {
    signal,
  })
  return normalize(data)
}
export async function original(id, signal) {
  const { data } = await api.get(
    root + '/' + encodeURIComponent(id) + '/download',
    { signal, responseType: 'blob', timeout: 90000 },
  )
  return data
}
export function deleteDocument(id) {
  return api.delete(root + '/' + encodeURIComponent(id), {
    headers: writeHeaders,
  })
}
export async function uploadDocument(file, signal, progress, version_of) {
  const form = new FormData()
  form.append('file', file)
  const { data } = await api.post(root + '/upload', form, {
    params: { version_of },
    headers: writeHeaders,
    signal,
    timeout: 120000,
    onUploadProgress: (e) => progress(Math.round((e.progress || 0) * 100)),
  })
  return normalize(data)
}
export function documentError(error) {
  const status = error.response?.status
  return (
    {
      400: 'The upload request was invalid.',
      401: 'Your session expired. Sign in again.',
      403: 'Request blocked. Reopen DocuMind from its configured address.',
      404: 'Document unavailable.',
      409: 'This file is already in your library.',
      413: error.response?.data?.detail?.includes('quota')
        ? 'Storage quota exceeded.'
        : 'File exceeds the upload limit.',
      415: 'Unsupported file format or incorrect extension.',
      422: 'Check the filename, file content and preview limits.',
      429: 'Too many requests. Wait a moment and retry.',
      503: 'Document storage is temporarily unavailable.',
    }[status] || 'Could not reach the document service. Please try again.'
  )
}

export async function getExtraction(id, signal) {
  const { data } = await api.get(
    root + '/' + encodeURIComponent(id) + '/extraction',
    { signal },
  )
  return data
}
export function retryExtraction(id) {
  return api.post(
    root + '/' + encodeURIComponent(id) + '/retry',
    {},
    { headers: writeHeaders },
  )
}

export async function getUnderstanding(id, signal) {
  const { data } = await api.get(
    root + '/' + encodeURIComponent(id) + '/understanding',
    { signal },
  )
  return data
}
export function saveCategory(id, category) {
  return api.patch(
    root + '/' + encodeURIComponent(id) + '/category',
    { category },
    { headers: writeHeaders },
  )
}
export function retryUnderstanding(id) {
  return api.post(
    root + '/' + encodeURIComponent(id) + '/understanding/retry',
    {},
    { headers: writeHeaders },
  )
}

export async function indexStatus(id, signal) {
  const { data } = await api.get(
    root + '/' + encodeURIComponent(id) + '/embeddings',
    { signal },
  )
  return data
}
export async function reprocessIndex(id) {
  const { data } = await api.post(
    root + '/' + encodeURIComponent(id) + '/embeddings/reprocess',
    {},
    { headers: writeHeaders },
  )
  return data
}
