import { sizeLabel } from '../features/workspace'
import { Link } from 'react-router-dom'
const colors = [
  '#B84A2B',
  '#526B50',
  '#D98B56',
  '#997C66',
  '#C3B794',
  '#8A3D27',
  '#73896E',
  '#DB9F84',
]
export function Insights({ data }) {
  const entries = Object.entries(data.categories).sort((a, b) => b[1] - a[1])
  const total = entries.reduce((n, [, v]) => n + v, 0)

  const stops = entries
    .map(([, count], i) => {
      const start = entries
        .slice(0, i)
        .reduce((sum, [, n]) => sum + (100 * n) / total, 0)
      const pos = start + (100 * count) / total
      return colors[i % colors.length] + ' ' + start + '% ' + pos + '%'
    })
    .join(',')
  return (
    <div className="columns insights">
      <section className="panel flow">
        <div className="row justify-between">
          <h2>Document categories</h2>
          <Link to="/analysis" className="textlink">
            Analyze
          </Link>
        </div>
        {total ? (
          <div className="category">
            <div
              className="donut"
              style={{ background: 'conic-gradient(' + stops + ')' }}
            >
              <strong>{total}</strong>
            </div>
            <ul>
              {entries.map(([k, v], i) => (
                <li key={k}>
                  <i style={{ background: colors[i % colors.length] }} />
                  {k}
                  <b>{v}</b>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <p>Categories appear as you add documents.</p>
        )}
        <div className="storage">
          <p>
            {sizeLabel(data.storage)} of {sizeLabel(data.quota)} used
          </p>
          <progress
            aria-label="Storage usage"
            value={data.storage}
            max={data.quota}
          />
        </div>
      </section>
      <section className="panel">
        <h2>Recent activity</h2>
        {data.activity.length ? (
          <ol className="timeline">
            {data.activity.slice(0, 5).map((a, i) => (
              <li key={i}>
                {a.action}
                <small>
                  {new Date(a.time).toLocaleString([], {
                    day: 'numeric',
                    month: 'short',
                    hour: '2-digit',
                    minute: '2-digit',
                  })}
                </small>
              </li>
            ))}
          </ol>
        ) : (
          <p className="mt-4">
            New uploads, searches and assistant responses will appear here.
          </p>
        )}
      </section>
    </div>
  )
}
