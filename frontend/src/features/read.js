import { unzipSync, strFromU8 } from 'fflate'

function wordText(bytes) {
  const name = 'word/document.xml'
  const xml = unzipSync(bytes, {
    filter: (f) =>
      f.name === name && f.originalSize > 0 && f.originalSize <= 4_000_000,
  })[name]
  if (!xml) throw Error()
  const source = strFromU8(xml)
  if (/<!DOCTYPE/i.test(source)) throw Error()
  const dom = new DOMParser().parseFromString(source, 'application/xml')
  if (dom.querySelector('parsererror')) throw Error()
  const paragraphs = [...dom.getElementsByTagNameNS('*', 'p')]
  if (!paragraphs.length) throw Error()
  return paragraphs
    .map((p) =>
      [...p.getElementsByTagNameNS('*', 't')]
        .map((t) => t.textContent)
        .join(''),
    )
    .join('\n\n')
}

export async function openPdf(file) {
  const pdf = await import('pdfjs-dist')
  pdf.GlobalWorkerOptions.workerSrc = (
    await import('pdfjs-dist/build/pdf.worker.min.mjs?url')
  ).default
  return pdf.getDocument({
    data: await file.arrayBuffer(),
    maxImageSize: 16000000,
    disableWorkerRendering: true,
  })
}
async function pdfPages(file) {
  const task = await openPdf(file)
  try {
    const pdf = await task.promise
    if (pdf.numPages > 100) throw Error()
    let total = 0
    const pages = []
    for (let n = 1; n <= pdf.numPages; n++) {
      const page = await pdf.getPage(n)
      const content = await page.getTextContent()
      const text = content.items
        .map((i) => (i.str ? i.str + (i.hasEOL ? '\n' : ' ') : ''))
        .join('')
        .trim()
      total += text.length
      if (total > 500000) throw Error()
      pages.push(text)
    }
    return pages
  } finally {
    await task.destroy()
  }
}

export async function readPages(file, type) {
  if (type === 'DOCX')
    return [wordText(new Uint8Array(await file.arrayBuffer()))]
  if (type === 'PDF') return pdfPages(file)
  return []
}
