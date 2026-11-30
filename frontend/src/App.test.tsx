import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import App from './App.tsx'

afterEach(() => sessionStorage.clear())

describe('App', () => {
  it('asks a signed-out visitor to sign in', async () => {
    render(<App />)
    expect(screen.getByRole('heading', { name: 'GroundCheck' })).toBeInTheDocument()
    expect(await screen.findByRole('form', { name: 'Sign in' })).toBeInTheDocument()
    expect(screen.getByText(/Research prototype evaluated on public datasets\. Not validated for production use\./)).toBeInTheDocument()
  })
})
