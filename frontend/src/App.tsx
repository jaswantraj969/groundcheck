import { useCallback, useEffect, useState } from 'react'
import { ApiError, api, getToken, setToken, type Answer, type Me } from './api/types.ts'
import { AnswerView } from './components/AnswerView.tsx'
import { PolicyBanner } from './components/PolicyBanner.tsx'
import { Admin } from './pages/Admin.tsx'

function Login({ onDone }: { onDone: () => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const reply = await api.login(email, password)
      setToken(reply.token)
      onDone()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'sign-in failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} aria-label="Sign in" className="max-w-sm space-y-3">
      <label className="block text-sm">
        E-mail
        <input
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          autoComplete="username"
          className="block w-full rounded border px-3 py-2"
        />
      </label>
      <label className="block text-sm">
        Password
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
          className="block w-full rounded border px-3 py-2"
        />
      </label>
      <button type="submit" disabled={busy} className="rounded bg-slate-800 px-4 py-2 text-white disabled:opacity-50">
        Sign in
      </button>
      {error && (
        <p role="alert" className="text-rose-700">
          {error}
        </p>
      )}
    </form>
  )
}

function Chat({ me }: { me: Me }) {
  const [question, setQuestion] = useState('')
  const [answers, setAnswers] = useState<Answer[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (!question.trim()) return
    setBusy(true)
    setError(null)
    try {
      const answer = await api.ask(question.trim())
      setAnswers((prev) => [answer, ...prev])
      setQuestion('')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'request failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-4">
      <PolicyBanner point={me.policy.active} supportNote={me.policy.support_note} />
      <form onSubmit={submit} className="flex gap-2">
        <label htmlFor="question" className="sr-only">
          Question
        </label>
        <input
          id="question"
          value={question}
          maxLength={1000}
          onChange={(e) => setQuestion(e.target.value)}
          className="flex-1 rounded border px-3 py-2"
          placeholder="Ask about this workspace's documents"
        />
        <button type="submit" disabled={busy} className="rounded bg-slate-800 px-4 py-2 text-white disabled:opacity-50">
          {busy ? 'Checking…' : 'Ask'}
        </button>
      </form>
      {error && (
        <p role="alert" className="text-rose-700">
          {error}
        </p>
      )}
      {answers.map((a) => (
        <AnswerView key={a.question_id} answer={a} />
      ))}
    </div>
  )
}

export default function App() {
  const [me, setMe] = useState<Me | null>(null)
  const [view, setView] = useState<'chat' | 'admin'>('chat')
  const [checked, setChecked] = useState(false)

  const load = useCallback(() => {
    if (!getToken()) {
      setChecked(true)
      return
    }
    api
      .me()
      .then(setMe)
      .catch((e: unknown) => {
        if (e instanceof ApiError && e.status === 401) setToken(null)
        setMe(null)
      })
      .finally(() => setChecked(true))
  }, [])
  useEffect(load, [load])

  async function signOut() {
    try {
      await api.logout()
    } finally {
      setToken(null)
      setMe(null)
      setView('chat')
    }
  }

  return (
    <main className="mx-auto max-w-4xl space-y-4 p-6">
      <header className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold">GroundCheck</h1>
          <p className="text-slate-600">A RAG assistant that knows when not to answer.</p>
        </div>
        {me && (
          <nav aria-label="Main" className="flex items-center gap-3 text-sm">
            <span className="text-slate-600">
              {me.email} ({me.role}) · {me.workspace}
            </span>
            <button type="button" onClick={() => setView('chat')} aria-current={view === 'chat' ? 'page' : undefined} className="underline">
              Ask
            </button>
            {me.role === 'admin' && (
              <button
                type="button"
                onClick={() => setView('admin')}
                aria-current={view === 'admin' ? 'page' : undefined}
                className="underline"
              >
                Admin
              </button>
            )}
            <button type="button" onClick={signOut} className="underline">
              Sign out
            </button>
          </nav>
        )}
      </header>
      {checked && !me && <Login onDone={load} />}
      {me && view === 'chat' && <Chat me={me} />}
      {me && view === 'admin' && me.role === 'admin' && <Admin />}
      <footer className="pt-8 text-xs text-slate-500">
        Research prototype evaluated on public datasets. Not validated for production use. Built with Llama.
      </footer>
    </main>
  )
}
