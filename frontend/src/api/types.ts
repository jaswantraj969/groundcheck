import { z } from 'zod'

// Claim labels are faithfulness only (ADR-0014): "found" = the labelling verifier found the
// claim in its cited passage. They say nothing about whether the answer is correct.
export const ClaimSchema = z.object({
  text: z.string(),
  cited_chunk_ids: z.array(z.string()),
  support: z.number().nullable(),
  status: z.enum(['found', 'not_found', 'unchecked']),
})

export const SourceSchema = z.object({
  chunk_id: z.string(),
  document_id: z.string(),
  document_title: z.string(),
  section_title: z.string(),
  page: z.number().nullable(),
  start_char: z.number(),
  end_char: z.number(),
  text: z.string(),
  scores: z.record(z.string(), z.number().nullable()),
})

export const PointSchema = z.object({
  // Preformatted by the backend with the same rounding as the results tables.
  display: z.object({
    target_coverage: z.string(),
    test_coverage: z.string(),
    test_error: z.string(),
    test_error_ci95: z.string(),
    calibration_coverage: z.string(),
    calibration_error: z.string(),
  }),
  level: z.string(),
  target_coverage: z.number(),
  threshold: z.number(),
  test_coverage: z.number(),
  test_coverage_ci95: z.array(z.number()),
  test_error: z.number(),
  test_error_ci95: z.array(z.number()),
  test_n: z.number(),
  calibration_coverage: z.number(),
  calibration_error: z.number(),
  statement: z.string(),
})

export const PolicySchema = z.object({
  active: PointSchema,
  points: z.array(PointSchema),
  system: z.string(),
  support_note: z.string(),
})

export const AnswerSchema = z.object({
  question_id: z.string(),
  question: z.string(),
  decision: z.enum(['answered', 'abstained']),
  reason_code: z.string(),
  reason: z.string(),
  claims: z.array(ClaimSchema),
  sources: z.array(SourceSchema),
  retrieval_score: z.number().nullable(),
  operating_point: PointSchema,
  support_note: z.string(),
})

export const MeSchema = z.object({
  email: z.string(),
  role: z.enum(['admin', 'member']),
  workspace: z.string(),
  policy: PolicySchema,
})

export const DocumentSchema = z.object({
  id: z.string(),
  title: z.string(),
  media_type: z.string(),
  bytes: z.number(),
  status: z.string(),
  error: z.string(),
  attribution: z.string(),
  chunks: z.number(),
  created_at: z.string(),
})

export const TraceRowSchema = z.object({
  id: z.string(),
  question: z.string(),
  decision: z.string(),
  reason_code: z.string(),
  operating_point: z.string(),
  retrieval_score: z.number().nullable(),
  seconds: z.number(),
  feedback: z.string().nullable(),
  created_at: z.string(),
})

export const TraceSchema = z.object({
  id: z.string(),
  question: z.string(),
  decision: z.string(),
  reason_code: z.string(),
  operating_point: z.string(),
  retrieval_score: z.number().nullable(),
  response: z.record(z.string(), z.unknown()),
  trace: z.record(z.string(), z.unknown()),
  feedback: z.array(z.object({ rating: z.string(), comment: z.string() })),
  created_at: z.string(),
})

export const AuditSchema = z.object({
  action: z.string(),
  user: z.string().nullable(),
  detail: z.record(z.string(), z.unknown()),
  created_at: z.string(),
})

export const UserSchema = z.object({ id: z.string(), email: z.string(), role: z.string(), disabled: z.boolean() })

export const EvaluationSchema = z.object({
  sources: z.record(z.string(), z.string()),
  sections: z.array(
    z.object({
      title: z.string(),
      notes: z.array(z.string()),
      tables: z.array(z.object({ header: z.array(z.string()), rows: z.array(z.array(z.string())) })),
    }),
  ),
  support_note: z.string(),
})

export type Claim = z.infer<typeof ClaimSchema>
export type Source = z.infer<typeof SourceSchema>
export type Point = z.infer<typeof PointSchema>
export type Policy = z.infer<typeof PolicySchema>
export type Answer = z.infer<typeof AnswerSchema>
export type Me = z.infer<typeof MeSchema>
export type DocumentRow = z.infer<typeof DocumentSchema>
export type TraceRow = z.infer<typeof TraceRowSchema>
export type Trace = z.infer<typeof TraceSchema>
export type AuditRow = z.infer<typeof AuditSchema>
export type UserRow = z.infer<typeof UserSchema>
export type Evaluation = z.infer<typeof EvaluationSchema>

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

// The session token lives in sessionStorage: it ends with the tab and is never a cookie, so
// requests cannot be forged from another site.
const TOKEN_KEY = 'groundcheck.token'

export function getToken(): string | null {
  try {
    return sessionStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export function setToken(token: string | null): void {
  try {
    if (token) sessionStorage.setItem(TOKEN_KEY, token)
    else sessionStorage.removeItem(TOKEN_KEY)
  } catch {
    // storage unavailable: the session lasts only while the page is open
  }
}

async function request<T>(path: string, schema: z.ZodType<T>, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  const response = await fetch(`/api${path}`, { ...init, headers })
  if (!response.ok) {
    let detail = `request failed (${response.status})`
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') detail = body.detail
    } catch {
      // not JSON
    }
    throw new ApiError(response.status, detail)
  }
  return schema.parse(await response.json())
}

const Ok = z.record(z.string(), z.unknown())

export const api = {
  login: (email: string, password: string) =>
    request('/auth/login', z.object({ token: z.string(), role: z.string(), email: z.string(), workspace: z.string() }), {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  logout: () => request('/auth/logout', Ok, { method: 'POST' }),
  me: () => request('/me', MeSchema),
  ask: (question: string) => request('/ask', AnswerSchema, { method: 'POST', body: JSON.stringify({ question }) }),
  feedback: (question_id: string, rating: 'up' | 'down', comment: string) =>
    request('/feedback', Ok, { method: 'POST', body: JSON.stringify({ question_id, rating, comment }) }),
  documents: () => request('/admin/documents', z.array(DocumentSchema)),
  upload: (file: File, title: string, attribution: string) => {
    const form = new FormData()
    form.append('file', file)
    form.append('title', title)
    form.append('attribution', attribution)
    return request('/admin/documents', Ok, { method: 'POST', body: form })
  },
  deleteDocument: (id: string) => request(`/admin/documents/${id}`, Ok, { method: 'DELETE' }),
  settings: () => request('/admin/settings', z.object({ workspace: z.string(), policy: PolicySchema })),
  saveSettings: (operating_point: string) =>
    request('/admin/settings', z.object({ workspace: z.string(), policy: PolicySchema }), {
      method: 'PUT',
      body: JSON.stringify({ operating_point }),
    }),
  traces: () => request('/admin/traces', z.array(TraceRowSchema)),
  trace: (id: string) => request(`/admin/traces/${id}`, TraceSchema),
  audit: () => request('/admin/audit', z.array(AuditSchema)),
  users: () => request('/admin/users', z.array(UserSchema)),
  createUser: (email: string, password: string, role: string) =>
    request('/admin/users', Ok, { method: 'POST', body: JSON.stringify({ email, password, role }) }),
  evaluation: () => request('/admin/evaluation', EvaluationSchema),
}
