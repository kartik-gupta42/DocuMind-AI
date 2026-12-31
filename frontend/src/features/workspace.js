import { createContext, useContext } from 'react'

export const Workspace = createContext(null)
export const useWorkspace = () => useContext(Workspace)
export const sizeLabel = (bytes) =>
  bytes < 1024
    ? bytes + ' B'
    : bytes < 1048576
      ? Math.ceil(bytes / 1024) + ' KB'
      : bytes<1073741824?(bytes / 1048576).toFixed(1) + ' MB':(bytes/1073741824).toFixed(1)+' GB'
export const formats = ['PDF', 'DOCX', 'PNG', 'JPG']
export const pageText = (doc) => doc?.pages?.join('\n\n') || ''
export function terms(text) {
  const counts = new Map()
  for (const word of text.toLowerCase().match(/[\p{L}][\p{L}\p{M}]{3,}/gu) ||
    []) {
    if (
      ![
        'that',
        'this',
        'from',
        'with',
        'have',
        'were',
        'which',
        'their',
        'these',
        'will',
        'into',
        'they',
        'और',
        'लिए',
      ].includes(word)
    )
      counts.set(word, (counts.get(word) || 0) + 1)
  }
  return [...counts].sort((a, b) => b[1] - a[1])
}
