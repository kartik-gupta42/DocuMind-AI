import { ScanText, RefreshCw } from 'lucide-react'
import { Action } from './UI'
const errors = {
  missing_resource:
    'The original file or OCR models are unavailable. Restore them before retrying.',
  timeout: 'Extraction exceeded the ten-minute limit.',
  text_limit: 'The document exceeds the extraction text limit.',
  extraction_failed:
    'Text could not be read. Check the source quality or retry extraction.',
}
const methods = {
  digital: 'Digital PDF',
  ocr: 'PaddleOCR',
  docx: 'Word document',
  blank: 'Blank page',
}

export default function ExtractedText({ state, number }) {
  const { result, error, busy, retry } = state
  const page = result?.pages[number - 1]
  const meta = result?.metadata
  return (
    <section className="panel flow extraction">
      <div className="row justify-between">
        <h2 className="row">
          <ScanText />
          Extracted text
        </h2>
        {result?.attempts > 0 && <small>Attempt {result.attempts}</small>}
      </div>
      {error ? (
        <>
          <p role="alert">{error}</p>
          <Action secondary onClick={retry}>
            Refresh status
          </Action>
        </>
      ) : result?.status === 'failed' ? (
        <>
          <p role="alert">
            {errors[result.error_code] || errors.extraction_failed}
          </p>
          <Action icon={RefreshCw} onClick={retry}>
            Retry extraction
          </Action>
        </>
      ) : !result || ['pending', 'processing'].includes(result.status) ? (
        <p role="status">
          {busy
            ? 'Refreshing…'
            : result?.status === 'processing'
              ? 'Extracting text…'
              : 'Waiting for extraction…'}{' '}
          You can leave this page.
        </p>
      ) : page ? (
        <>
          <div className="row flex-wrap">
            <strong>
              {page.method === 'docx'
                ? 'Document body'
                : 'Page ' + number + ' / ' + result.pages.length}
            </strong>
            <span>{methods[page.method] || 'Text'}</span>
            {page.confidence != null && (
              <span>
                Mean line confidence {(100 * page.confidence).toFixed(1)}%
              </span>
            )}
            {page.method === 'ocr' && page.locator && (
              <span>{page.locator}</span>
            )}
          </div>
          <div className="prose-text extracted-body" key={number}>
            {page.content || 'No text on this page.'}
          </div>
          {meta && Object.keys(meta).length > 0 && (
            <details>
              <summary>Document metadata</summary>
              <dl>
                {Object.entries(meta)
                  .filter(([key]) => key !== 'version_group')
                  .map(([name, value]) => (
                    <div key={name}>
                      <dt>{name}</dt>
                      <dd>
                        {name === 'tables' && Array.isArray(value)
                          ? value.map((table, i) => (
                              <div key={i}>
                                <strong>Page {table.page}</strong>
                                <div className="table-scroll">
                                  <table>
                                    <tbody>
                                      {table.rows.map((row, j) => (
                                        <tr key={j}>
                                          {row.map((cell, k) => (
                                            <td key={k}>{cell}</td>
                                          ))}
                                        </tr>
                                      ))}
                                    </tbody>
                                  </table>
                                </div>
                              </div>
                            ))
                          : Array.isArray(value)
                            ? value.join(' · ')
                            : String(value)}
                      </dd>
                    </div>
                  ))}
              </dl>
            </details>
          )}
        </>
      ) : (
        <p>No extracted text available.</p>
      )}
    </section>
  )
}
