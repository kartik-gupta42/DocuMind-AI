import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  ResponsiveContainer,
  CartesianGrid,
} from 'recharts'
import { ChartNoAxesColumn } from 'lucide-react'
import { Title, Empty, AddFiles, Action } from '../components/UI'
import { useLibrary } from '../features/library'
import { formatsByMime } from '../api/documents'
import { Insights } from '../components/Insights'
import { useInsights } from '../features/useInsights'
import { formats, sizeLabel } from '../features/workspace'
function Bars({ rows, field, color = '#526B50', integer = true }) {
  return (
    <ResponsiveContainer
      width="100%"
      height={Math.max(130, rows.length * 48 + 36)}
      minWidth={0}
    >
      <BarChart data={rows} layout="vertical" margin={{ left: 0, right: 12 }}>
        <YAxis
          type="category"
          dataKey="label"
          width={120}
          stroke="var(--muted)"
          fontSize={12}
          interval={0}
        />
        <XAxis
          type="number"
          allowDecimals={!integer}
          stroke="var(--muted)"
          fontSize={11}
        />
        <Bar
          dataKey={field}
          fill={color}
          maxBarSize={20}
          radius={[0, 6, 6, 0]}
          isAnimationActive={false}
        />
      </BarChart>
    </ResponsiveContainer>
  )
}

export default function Analytics() {
  const { data, error: failed, retry: reload } = useInsights()
  const { data: summary, loading, error, retry } = useLibrary({ page_size: 1 })
  if (loading)
    return (
      <main className="panel" role="status">
        Loading analytics…
      </main>
    )
  if (error)
    return (
      <main className="panel">
        <p role="alert">{error}</p>
        <Action onClick={retry}>Retry</Action>
      </main>
    )
  if (!summary)
    return (
      <main className="panel">
        <Empty
          title="Log in to view analytics"
          detail="See format and size statistics for your library."
        >
          <Action to="/login">Log in</Action>
        </Empty>
      </main>
    )
  if (failed)
    return (
      <main className="panel">
        <p role="alert">Activity unavailable.</p>
        <Action onClick={reload}>Retry</Action>
      </main>
    )
  if (!data) return <main role="status">Loading activity...</main>
  const jobs = data.jobs.map((j) => ({
    ...j,
    label:
      ({ understand: 'Analysis', embed: 'Index', extract: 'Text' }[j.stage] ||
        j.stage) +
      ' / ' +
      j.status,
  }))
  const usage = Object.entries(data.usage).map(([label, count]) => ({
    label,
    count,
  }))
  const files = formats.map((type) => ({
    type,
    files:
      summary.formats[
        Object.keys(formatsByMime).find((m) => formatsByMime[m] === type)
      ] || 0,
  }))
  return (
    <main className="flow">
      <Title
        title="Analytics"
        intro="Storage, document processing and account activity."
      />
      <div className="cards stat-cards">
        {[
          ['Saved files', summary.total],
          ['Total size', sizeLabel(summary.total_bytes)],
          ['Searches', data.usage.Search || 0],
          ['Assistant responses', data.usage['Assistant response'] || 0],
          [
            'Pending or processing',
            (data.statuses.pending || 0) + (data.statuses.processing || 0),
          ],
          ['Extraction failures', data.statuses.failed || 0],
        ].map(([label, value]) => (
          <section key={label} className="panel">
            <p>{label}</p>
            <h2>{value}</h2>
          </section>
        ))}
      </div>
      <Insights data={data} />
      {data.jobs.length > 0 && (
        <section className="panel flow">
          <h2>Processing outcomes</h2>
          <div className="pair">
            <div>
              <p>Jobs</p>
              <Bars rows={jobs} field="count" />
            </div>
            <div>
              <p>Mean duration in seconds</p>
              <Bars
                rows={jobs.filter((j) => j.seconds != null)}
                integer={false}
                field="seconds"
                color="#B84A2B"
              />
            </div>
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Stage</th>
                  <th>Status</th>
                  <th>Jobs</th>
                  <th>Mean duration</th>
                </tr>
              </thead>
              <tbody>
                {data.jobs.map((j) => (
                  <tr key={j.stage + j.status}>
                    <td>{j.stage}</td>
                    <td>{j.status}</td>
                    <td>{j.count}</td>
                    <td>{j.seconds == null ? 'Pending' : j.seconds + ' s'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {!!usage.length && (
        <section className="panel flow">
          <h2>Recorded activity</h2>
          <Bars rows={usage} field="count" color="#B84A2B" />
          <p>{usage.map((x) => x.label + ' ' + x.count).join(' / ')}</p>
        </section>
      )}
      {summary.total ? (
        <div className="columns">
          <section className="panel flow">
            <h2>Files by format</h2>
            <ResponsiveContainer width="100%" height={240} minWidth={0}>
              <BarChart data={files}>
                <CartesianGrid vertical={false} stroke="var(--line)" />
                <XAxis dataKey="type" stroke="var(--muted)" />
                <YAxis allowDecimals={false} width={30} stroke="var(--muted)" />
                <Bar
                  isAnimationActive={false}
                  dataKey="files"
                  fill="#B84A2B"
                  radius={[7, 7, 0, 0]}
                  maxBarSize={55}
                />
              </BarChart>
            </ResponsiveContainer>
            <p>
              {files.map((item) => item.type + ' ' + item.files).join(' · ')}
            </p>
          </section>
          <section className="panel flow">
            <h2>File availability</h2>
            <p>Files marked ready</p>
            <h1>
              {summary.ready} of {summary.total}
            </h1>
            <p>
              Ready files have completed text extraction, including OCR for
              scanned pages.
            </p>
          </section>
        </div>
      ) : (
        <section className="panel">
          <Empty
            icon={ChartNoAxesColumn}
            title="No file activity yet"
            detail="Add a document to see format and text availability charts."
          >
            <AddFiles />
          </Empty>
        </section>
      )}
    </main>
  )
}
