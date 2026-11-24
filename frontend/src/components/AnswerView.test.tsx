import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Answer } from '../api/types.ts'
import { AnswerView } from './AnswerView.tsx'

const source = {
  chunk_id: 'c1',
  document_id: 'd1',
  section_title: 'Pods',
  page: null,
  start_char: 0,
  end_char: 20,
  text: 'A Pod is the smallest unit.',
  scores: { rrf: 0.03 },
}

function make(overrides: Partial<Answer>): Answer {
  return {
    question: 'q',
    decision: 'answered',
    reason: 'All statements are supported.',
    claims: [],
    sources: [source],
    answer_score: 0.9,
    trace: {},
    ...overrides,
  }
}

describe('AnswerView', () => {
  it('marks supported and dropped claims and opens the cited source', async () => {
    render(
      <AnswerView
        answer={make({
          decision: 'answered_with_drops',
          claims: [
            { text: 'A Pod is the smallest unit.', cited_chunk_ids: ['c1'], support: 0.95, status: 'supported' },
            { text: 'Pods run on the moon.', cited_chunk_ids: ['c1'], support: 0.02, status: 'dropped' },
          ],
        })}
      />,
    )
    const items = screen.getAllByRole('listitem')
    expect(items[0]).toHaveAttribute('data-status', 'supported')
    expect(items[1]).toHaveAttribute('data-status', 'dropped')
    await userEvent.click(screen.getAllByRole('button', { name: 'Show source 1' })[0])
    expect(screen.getByRole('complementary', { name: 'Source passage' })).toHaveTextContent('smallest unit')
  })

  it('shows the abstention message with its reason', () => {
    render(<AnswerView answer={make({ decision: 'abstained', reason: 'No statement is supported.' })} />)
    expect(screen.getByRole('status')).toHaveTextContent('handed to a person')
    expect(screen.getByRole('status')).toHaveTextContent('No statement is supported.')
  })
})
