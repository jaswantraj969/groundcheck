import { z } from 'zod'

export const ClaimSchema = z.object({
  text: z.string(),
  cited_chunk_ids: z.array(z.string()),
  support: z.number().nullable(),
  status: z.enum(['supported', 'dropped', 'unchecked']),
})

export const SourceSchema = z.object({
  chunk_id: z.string(),
  document_id: z.string(),
  section_title: z.string(),
  page: z.number().nullable(),
  start_char: z.number(),
  end_char: z.number(),
  text: z.string(),
  scores: z.record(z.string(), z.number().nullable()),
})

export const AnswerSchema = z.object({
  question: z.string(),
  decision: z.enum(['answered', 'answered_with_drops', 'abstained']),
  reason: z.string(),
  claims: z.array(ClaimSchema),
  sources: z.array(SourceSchema),
  answer_score: z.number().nullable(),
  trace: z.record(z.string(), z.unknown()),
})

export type Claim = z.infer<typeof ClaimSchema>
export type Source = z.infer<typeof SourceSchema>
export type Answer = z.infer<typeof AnswerSchema>

export async function ask(question: string, workspace = 'demo'): Promise<Answer> {
  const response = await fetch('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, workspace }),
  })
  if (!response.ok) throw new Error(`request failed (${response.status})`)
  return AnswerSchema.parse(await response.json())
}
