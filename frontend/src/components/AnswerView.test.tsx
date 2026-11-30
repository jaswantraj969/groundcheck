import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Answer, Point } from '../api/types.ts'
import { AnswerView } from './AnswerView.tsx'
import { PolicyBanner } from './PolicyBanner.tsx'

const point: Point = {
  display: {
    target_coverage: '20.0%',
    test_coverage: '24.2%',
    test_error: '31.8%',
    test_error_ci95: '27.7%–36.2%',
    calibration_coverage: '20.0%',
    calibration_error: '40.2%',
  },
  level: '0.2',
  target_coverage: 0.2,
  threshold: 6.921546936035156,
  test_coverage: 0.242,
  test_coverage_ci95: [0.212, 0.274],
  test_error: 0.3181818181818182,
  test_error_ci95: [0.277, 0.362],
  test_n: 2000,
  calibration_coverage: 0.2,
  calibration_error: 0.4025,
  statement: '24.2% answered, 31.8% of those wrong — measured on SQuAD 2.0 test; may differ on your documents',
}
const NOTE =
  'Source support is not the same as correctness: on SQuAD 2.0 these checks did not predict whether an answer was right.'

const source = {
  chunk_id: 'c1',
  document_id: 'd1',
  document_title: 'III. Config',
  section_title: 'Store config in the environment',
  page: null,
  start_char: 0,
  end_char: 20,
  text: 'Store config in environment variables.',
  scores: { rerank: 8.1 },
}

function make(overrides: Partial<Answer>): Answer {
  return {
    question_id: 'q1',
    question: 'Where is config stored?',
    decision: 'answered',
    reason_code: 'answered',
    reason: 'Answered from the cited passages.',
    claims: [],
    sources: [source],
    retrieval_score: 8.1,
    operating_point: point,
    support_note: NOTE,
    ...overrides,
  }
}

afterEach(() => vi.restoreAllMocks())

describe('AnswerView', () => {
  it('labels claims by source support only and opens the cited source', async () => {
    render(
      <AnswerView
        answer={make({
          claims: [
            { text: 'Config is stored in environment variables.', cited_chunk_ids: ['c1'], support: 0.95, status: 'found' },
            { text: 'Config is stored on the moon.', cited_chunk_ids: ['c1'], support: 0.02, status: 'not_found' },
          ],
        })}
      />,
    )
    const items = screen.getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('Found in source')
    expect(items[1]).toHaveTextContent('Not found in source')
    expect(screen.getByText(NOTE)).toBeInTheDocument()
    // No wording that implies correctness.
    expect(document.body.textContent).not.toMatch(/\b(supported|verified|correct answer|accurate)\b/i)
    await userEvent.click(screen.getAllByRole('button', { name: 'Show source 1' })[0])
    expect(screen.getByRole('complementary', { name: 'Source passage' })).toHaveTextContent('environment variables')
  })

  it('shows the abstention message with its reason and no claims', () => {
    render(
      <AnswerView
        answer={make({
          decision: 'abstained',
          reason_code: 'low_retrieval_score',
          reason: 'The best matching passage is not a close enough match.',
          retrieval_score: 4.2,
        })}
      />,
    )
    const status = screen.getAllByRole('status')[0]
    expect(status).toHaveTextContent('handed to a person')
    expect(status).toHaveTextContent('not a close enough match')
    expect(status).toHaveTextContent('Best passage score 4.20; this workspace answers from 6.92')
    expect(screen.queryAllByRole('listitem')).toHaveLength(0)
  })

  it('renders hostile text from documents and the model as text, never as markup', async () => {
    const hostile = '<img src=x onerror="window.pwned=1"><script>window.pwned=1</script>'
    render(
      <AnswerView
        answer={make({
          claims: [{ text: hostile, cited_chunk_ids: ['c1'], support: 0.9, status: 'found' }],
          sources: [{ ...source, text: hostile }],
        })}
      />,
    )
    expect(screen.getAllByRole('listitem')[0]).toHaveTextContent(hostile)
    await userEvent.click(screen.getByRole('button', { name: 'Show source 1' }))
    expect(screen.getByRole('complementary', { name: 'Source passage' })).toHaveTextContent(hostile)
    expect(document.querySelector('script, img')).toBeNull()
    expect((window as unknown as { pwned?: number }).pwned).toBeUndefined()
  })

  it('sends feedback for the question', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(JSON.stringify({ status: 'recorded' }), { status: 200 }))
    render(<AnswerView answer={make({ claims: [] })} />)
    await userEvent.type(screen.getByLabelText('Comment'), 'helpful')
    await userEvent.click(screen.getByRole('button', { name: 'Yes' }))
    expect(fetchMock).toHaveBeenCalledOnce()
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/feedback')
    expect(JSON.parse(String(init?.body))).toEqual({ question_id: 'q1', rating: 'up', comment: 'helpful' })
    expect(await screen.findByText('Feedback recorded.')).toBeInTheDocument()
  })
})

describe('PolicyBanner', () => {
  it('states the measured numbers with their source and caveat, not a promise', () => {
    render(<PolicyBanner point={point} supportNote={NOTE} />)
    const banner = screen.getByLabelText('Answer policy')
    expect(banner).toHaveTextContent(
      '24.2% answered, 31.8% of those wrong — measured on SQuAD 2.0 test; may differ on your documents',
    )
    expect(banner).toHaveTextContent(NOTE)
    expect(banner.textContent).not.toMatch(/guarantee|at most|will not exceed|promise/i)
  })
})
