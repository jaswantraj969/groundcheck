import { useState } from 'react'
import { ask, type Answer } from './api/types.ts'
import { AnswerView } from './components/AnswerView.tsx'

export default function App() {
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (!question.trim()) return
    setBusy(true)
    setError(null)
    try {
      setAnswer(await ask(question.trim()))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'request failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="mx-auto max-w-3xl space-y-4 p-6">
      <header>
        <h1 className="text-2xl font-semibold">GroundCheck</h1>
        <p className="text-slate-600">A RAG assistant that knows when not to answer.</p>
      </header>
      <form onSubmit={submit} className="flex gap-2">
        <label htmlFor="question" className="sr-only">
          Question
        </label>
        <input
          id="question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          className="flex-1 rounded border px-3 py-2"
          placeholder="Ask about your documents"
        />
        <button type="submit" disabled={busy} className="rounded bg-slate-800 px-4 py-2 text-white disabled:opacity-50">
          {busy ? 'Checking…' : 'Ask'}
        </button>
      </form>
      {error && <p role="alert" className="text-rose-700">{error}</p>}
      {answer && <AnswerView answer={answer} />}
      <footer className="pt-8 text-xs text-slate-500">Built with Llama.</footer>
    </main>
  )
}
