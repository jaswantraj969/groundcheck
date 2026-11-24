import { useState } from 'react'
import type { Answer, Source } from '../api/types.ts'

const STATUS_STYLE = {
  supported: 'bg-emerald-50 border-emerald-300',
  dropped: 'bg-rose-50 border-rose-300 line-through text-slate-500',
  unchecked: 'bg-slate-50 border-slate-300',
} as const

const STATUS_LABEL = {
  supported: 'Supported',
  dropped: 'Dropped: not supported by the cited passage',
  unchecked: 'Not checked',
} as const

export function AnswerView({ answer }: { answer: Answer }) {
  const [open, setOpen] = useState<Source | null>(null)
  const sourceById = new Map(answer.sources.map((s) => [s.chunk_id, s]))
  const numberOf = new Map(answer.sources.map((s, i) => [s.chunk_id, i + 1]))

  return (
    <section aria-label="Answer" className="space-y-3">
      {answer.decision === 'abstained' ? (
        <div role="status" className="rounded border border-amber-300 bg-amber-50 p-3">
          <p className="font-medium">No answer given. This question has been handed to a person.</p>
          <p className="text-sm text-slate-700">Reason: {answer.reason}</p>
        </div>
      ) : (
        <p className="text-sm text-slate-600">{answer.reason}</p>
      )}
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
            <span className="sr-only"> ({STATUS_LABEL[claim.status]})</span>
            <span className="ml-2 text-xs text-slate-500">{STATUS_LABEL[claim.status]}</span>
          </li>
        ))}
      </ul>
      {open && (
        <aside aria-label="Source passage" className="rounded border border-blue-200 bg-blue-50 p-3 text-sm">
          <div className="mb-1 flex justify-between">
            <strong>
              Source [{numberOf.get(open.chunk_id)}] {open.section_title}
              {open.page !== null ? `, page ${open.page}` : ''}
            </strong>
            <button type="button" onClick={() => setOpen(null)} className="text-blue-700 underline">
              Close
            </button>
          </div>
          <p className="whitespace-pre-wrap">{open.text}</p>
        </aside>
      )}
    </section>
  )
}
