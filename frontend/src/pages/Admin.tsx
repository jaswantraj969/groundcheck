import { useCallback, useEffect, useState } from 'react'
import {
  api,
  type AuditRow,
  type DocumentRow,
  type Evaluation,
  type Policy,
  type Trace,
  type TraceRow,
  type UserRow,
} from '../api/types.ts'

const TABS = ['Documents', 'Settings', 'Traces', 'Users', 'Audit log', 'Evaluation'] as const
type Tab = (typeof TABS)[number]

function useLoad<T>(load: () => Promise<T>): [T | null, string | null, () => void] {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const reload = useCallback(() => {
    load()
      .then((d) => {
        setData(d)
        setError(null)
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'request failed'))
  }, [load])
  useEffect(reload, [reload])
  return [data, error, reload]
}

function ErrorLine({ error }: { error: string | null }) {
  return error ? (
    <p role="alert" className="text-rose-700">
      {error}
    </p>
  ) : null
}

const pct = (x: number) => `${(100 * x).toFixed(1)}%`

function Documents() {
  const [docs, error, reload] = useLoad<DocumentRow[]>(api.documents)
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [attribution, setAttribution] = useState('')
  const [message, setMessage] = useState<string | null>(null)

  async function upload(event: React.FormEvent) {
    event.preventDefault()
    if (!file) return
    try {
      await api.upload(file, title, attribution)
      setMessage(`Uploaded ${file.name}; it is being processed.`)
      setTitle('')
      setAttribution('')
      reload()
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'upload failed')
    }
  }

  async function remove(doc: DocumentRow) {
    try {
      await api.deleteDocument(doc.id)
      reload()
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'delete failed')
    }
  }

  return (
    <div className="space-y-4">
      <form onSubmit={upload} className="space-y-2 rounded border p-3" aria-label="Upload a document">
        <p className="text-sm text-slate-600">PDF, HTML, Markdown or plain text; the type is checked from the content.</p>
        <label className="block text-sm">
          File
          <input type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block" />
        </label>
        <label className="block text-sm">
          Title (optional)
          <input value={title} onChange={(e) => setTitle(e.target.value)} className="block w-full rounded border px-2 py-1" />
        </label>
        <label className="block text-sm">
          Attribution / licence (optional)
          <input
            value={attribution}
            onChange={(e) => setAttribution(e.target.value)}
            className="block w-full rounded border px-2 py-1"
          />
        </label>
        <button type="submit" disabled={!file} className="rounded bg-slate-800 px-3 py-1 text-white disabled:opacity-50">
          Upload
        </button>
        {message && <p role="status">{message}</p>}
      </form>
      <button type="button" onClick={reload} className="text-sm text-blue-700 underline">
        Refresh
      </button>
      <ErrorLine error={error} />
      <table className="w-full text-left text-sm">
        <thead>
          <tr>
            <th>Title</th>
            <th>Status</th>
            <th>Chunks</th>
            <th>Type</th>
            <th>Attribution</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {docs?.map((d) => (
            <tr key={d.id} className="border-t align-top">
              <td>{d.title}</td>
              <td>
                {d.status}
                {d.error && <div className="text-xs text-rose-700">{d.error}</div>}
              </td>
              <td>{d.chunks}</td>
              <td>{d.media_type}</td>
              <td className="text-xs">{d.attribution}</td>
              <td>
                <button type="button" onClick={() => remove(d)} className="text-rose-700 underline">
                  Delete
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Settings() {
  const [data, error, reload] = useLoad(api.settings)
  const [message, setMessage] = useState<string | null>(null)

  async function choose(level: string) {
    try {
      await api.saveSettings(level)
      setMessage('Saved.')
      reload()
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'save failed')
    }
  }

  const policy: Policy | undefined = data?.policy
  return (
    <div className="space-y-3">
      <ErrorLine error={error} />
      <p className="text-sm">
        The answer setting is one of three operating points fixed before the final test. Each answers when the best
        passage&apos;s rerank score is at least its threshold. The numbers below were measured on SQuAD 2.0 test (2000
        questions) and on calibration; they may differ on your documents. No error rate is promised.
      </p>
      {policy && (
        <fieldset className="space-y-2">
          <legend className="font-medium">Operating point</legend>
          {policy.points.map((p) => (
            <label key={p.level} className="flex gap-2 rounded border p-2 text-sm">
              <input
                type="radio"
                name="point"
                checked={policy.active.level === p.level}
                onChange={() => choose(p.level)}
              />
              <span>
                <strong>{pct(p.target_coverage)} of calibration questions answered</strong> (threshold{' '}
                {p.threshold.toFixed(4)})
                <br />
                SQuAD 2.0 test: {pct(p.test_coverage)} answered, {pct(p.test_error)} of those wrong (95% interval{' '}
                {pct(p.test_error_ci95[0])}–{pct(p.test_error_ci95[1])}). Calibration: {pct(p.calibration_coverage)}{' '}
                answered, {pct(p.calibration_error)} wrong.
              </span>
            </label>
          ))}
        </fieldset>
      )}
      {message && <p role="status">{message}</p>}
    </div>
  )
}

function Traces() {
  const [rows, error] = useLoad<TraceRow[]>(api.traces)
  const [open, setOpen] = useState<Trace | null>(null)
  return (
    <div className="space-y-3">
      <ErrorLine error={error} />
      <table className="w-full text-left text-sm">
        <thead>
          <tr>
            <th>Question</th>
            <th>Decision</th>
            <th>Score</th>
            <th>Seconds</th>
            <th>Feedback</th>
          </tr>
        </thead>
        <tbody>
          {rows?.map((r) => (
            <tr key={r.id} className="border-t">
              <td>
                <button type="button" className="text-left text-blue-700 underline" onClick={() => api.trace(r.id).then(setOpen)}>
                  {r.question}
                </button>
              </td>
              <td>
                {r.decision} ({r.reason_code})
              </td>
              <td>{r.retrieval_score?.toFixed(2) ?? '–'}</td>
              <td>{r.seconds.toFixed(2)}</td>
              <td>{r.feedback ?? '–'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {open && (
        <section aria-label="Trace" className="rounded border p-3 text-sm">
          <h3 className="font-medium">{open.question}</h3>
          <pre className="mt-2 max-h-96 overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify(open.trace, null, 2)}</pre>
          <p>Feedback: {open.feedback.map((f) => `${f.rating}${f.comment ? `: ${f.comment}` : ''}`).join('; ') || 'none'}</p>
        </section>
      )}
    </div>
  )
}

function Users() {
  const [rows, error, reload] = useLoad<UserRow[]>(api.users)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState('member')
  const [message, setMessage] = useState<string | null>(null)

  async function create(event: React.FormEvent) {
    event.preventDefault()
    try {
      await api.createUser(email, password, role)
      setMessage(`Created ${email}.`)
      setEmail('')
      setPassword('')
      reload()
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'failed')
    }
  }

  return (
    <div className="space-y-3">
      <ErrorLine error={error} />
      <ul className="text-sm">
        {rows?.map((u) => (
          <li key={u.id}>
            {u.email} — {u.role}
            {u.disabled ? ' (disabled)' : ''}
          </li>
        ))}
      </ul>
      <form onSubmit={create} className="space-y-2 rounded border p-3 text-sm" aria-label="Add a user">
        <label className="block">
          E-mail
          <input value={email} onChange={(e) => setEmail(e.target.value)} className="block w-full rounded border px-2 py-1" />
        </label>
        <label className="block">
          Password (12 characters or more)
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="block w-full rounded border px-2 py-1"
            autoComplete="new-password"
          />
        </label>
        <label className="block">
          Role
          <select value={role} onChange={(e) => setRole(e.target.value)} className="block rounded border px-2 py-1">
            <option value="member">member</option>
            <option value="admin">admin</option>
          </select>
        </label>
        <button type="submit" className="rounded bg-slate-800 px-3 py-1 text-white">
          Add user
        </button>
        {message && <p role="status">{message}</p>}
      </form>
    </div>
  )
}

function Audit() {
  const [rows, error] = useLoad<AuditRow[]>(api.audit)
  return (
    <div>
      <ErrorLine error={error} />
      <table className="w-full text-left text-sm">
        <thead>
          <tr>
            <th>When (UTC)</th>
            <th>Who</th>
            <th>Action</th>
            <th>Detail</th>
          </tr>
        </thead>
        <tbody>
          {rows?.map((a, i) => (
            <tr key={i} className="border-t align-top">
              <td>{a.created_at.slice(0, 19).replace('T', ' ')}</td>
              <td>{a.user ?? 'command line'}</td>
              <td>{a.action}</td>
              <td className="text-xs">{JSON.stringify(a.detail)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function EvaluationView({ data }: { data: Evaluation }) {
  return (
    <div className="space-y-4 text-sm">
      <p>
        Generated from the final test result files (sha256 of each below); nothing on this page is typed by hand.{' '}
        {data.support_note}
      </p>
      {data.sections.map((s, i) => (
        <section key={i} className="space-y-2">
          {s.title && <h3 className="font-medium">{s.title}</h3>}
          {s.notes.map((n, j) => (
            <p key={j} className="text-slate-700">
              {n}
            </p>
          ))}
          {s.tables.map((t, j) => (
            <div key={j} className="overflow-x-auto">
              <table className="text-left text-xs">
                <thead>
                  <tr>
                    {t.header.map((h, k) => (
                      <th key={k} className="pr-3">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {t.rows.map((row, k) => (
                    <tr key={k} className="border-t">
                      {row.map((cell, m) => (
                        <td key={m} className="pr-3">
                          {cell}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </section>
      ))}
    </div>
  )
}

function EvaluationTab() {
  const [data, error] = useLoad<Evaluation>(api.evaluation)
  return (
    <div>
      <ErrorLine error={error} />
      {data && <EvaluationView data={data} />}
    </div>
  )
}

export function Admin() {
  const [tab, setTab] = useState<Tab>('Documents')
  return (
    <div className="space-y-4">
      <nav aria-label="Admin sections" className="flex flex-wrap gap-2">
        {TABS.map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setTab(t)}
            aria-current={tab === t ? 'page' : undefined}
            className={`rounded px-3 py-1 text-sm ${tab === t ? 'bg-slate-800 text-white' : 'border'}`}
          >
            {t}
          </button>
        ))}
      </nav>
      {tab === 'Documents' && <Documents />}
      {tab === 'Settings' && <Settings />}
      {tab === 'Traces' && <Traces />}
      {tab === 'Users' && <Users />}
      {tab === 'Audit log' && <Audit />}
      {tab === 'Evaluation' && <EvaluationTab />}
    </div>
  )
}
