import { useState } from 'react'
import { api, type Answer, type Source } from '../api/types.ts'

// Faithfulness labels only (ADR-0014): never "supported", "verified" or "correct".
const STATUS_STYLE = {
  found: 'border-emerald-300 bg-emerald-50',
  not_found: 'border-amber-300 bg-amber-50',
  unchecked: 'border-slate-300 bg-slate-50',
} as const

export const STATUS_LABEL = {
  found: 'Found in source',
  not_found: 'Not found in source',
  unchecked: 'Not checked',
} as const

function Feedback({ questionId }: { questionId: string }) {
  const [rating, setRating] = useState<'up' | 'down' | null>(null)
  const [comment, setComment] = useState('')
  const [state, setState] = useState<'idle' | 'sent' | 'error'>('idle')

  async function send(value: 'up' | 'down') {
    setRating(value)
    try {
      await api.feedback(questionId, value, comment)
      setState('sent')
    } catch {
      setState('error')
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2 text-sm" aria-label="Feedback">
      <span className="text-slate-600">Was this useful?</span>
      <button
        type="button"
        onClick={() => send('up')}
        aria-pressed={rating === 'up'}
        className="rounded border px-2 py-1 hover:bg-slate-100"
      >
        Yes
      </button>
      <button
        type="button"
        onClick={() => send('down')}
        aria-pressed={rating === 'down'}
        className="rounded border px-2 py-1 hover:bg-slate-100"
      >
        No
      </button>
      <label htmlFor={`comment-${questionId}`} className="sr-only">
        Comment
      </label>
      <input
        id={`comment-${questionId}`}
        value={comment}
        maxLength={1000}
        onChange={(e) => setComment(e.target.value)}
        placeholder="Optional comment (sent with Yes/No)"
        className="min-w-48 flex-1 rounded border px-2 py-1"
      />
      {state === 'sent' && <span role="status">Feedback recorded.</span>}
      {state === 'error' && <span role="alert">Feedback could not be sent.</span>}
    </div>
  )
}

export function AnswerView({ answer }: { answer: Answer }) {
  const [open, setOpen] = useState<Source | null>(null)
  const sourceById = new Map(answer.sources.map((s) => [s.chunk_id, s]))
  const numberOf = new Map(answer.sources.map((s, i) => [s.chunk_id, i + 1]))
  const point = answer.operating_point

  return (
    <section aria-label="Answer" className="space-y-3">
      <p className="text-sm font-medium text-slate-800">{answer.question}</p>
      {answer.decision === 'abstained' ? (
        <div role="status" className="rounded border border-amber-300 bg-amber-50 p-3">
          <p className="font-medium">No answer given. This question has been handed to a person.</p>
          <p className="text-sm text-slate-700">Reason: {answer.reason}</p>
          {answer.retrieval_score !== null && (
            <p className="text-xs text-slate-500">
              Best passage score {answer.retrieval_score.toFixed(2)}; this workspace answers from{' '}
              {point.threshold.toFixed(2)}.
            </p>
          )}
        </div>
      ) : (
        <>
          <ul className="space-y-2">
            {answer.claims.map((claim, i) => (
              <li key={i} className={`rounded border p-2 ${STATUS_STYLE[claim.status]}`} data-status={claim.status}>
                <span>{claim.text}</span>{' '}
                {claim.cited_chunk_ids.map((id) => (
                  <button
                    key={id}
                    type="button"
                    className="ml-1 rounded bg-white px-1 text-xs text-blue-700 underline"
                    onClick={() => setOpen(sourceById.get(id) ?? null)}
                    aria-label={`Show source ${numberOf.get(id) ?? '?'}`}
                  >
                    [{numberOf.get(id) ?? '?'}]
                  </button>
                ))}
                <span className="ml-2 text-xs text-slate-600">{STATUS_LABEL[claim.status]}</span>
              </li>
            ))}
          </ul>
          <p className="text-xs text-slate-500">{answer.support_note}</p>
        </>
      )}
      {open && (
        <aside aria-label="Source passage" className="rounded border border-blue-200 bg-blue-50 p-3 text-sm">
          <div className="mb-1 flex justify-between gap-2">
            <strong>
              Source [{numberOf.get(open.chunk_id)}] {open.document_title}
              {open.section_title && open.section_title !== open.document_title ? ` — ${open.section_title}` : ''}
              {open.page !== null ? `, page ${open.page}` : ''}
            </strong>
            <button type="button" onClick={() => setOpen(null)} className="text-blue-700 underline">
              Close
            </button>
          </div>
          <p className="whitespace-pre-wrap">{open.text}</p>
        </aside>
      )}
      <Feedback questionId={answer.question_id} />
    </section>
  )
}
