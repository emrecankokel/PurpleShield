import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import App from './App'

describe('App', () => {
  it('shows the API as online when the health check succeeds', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(Response.json({ status: 'ok' }))

    render(<App />)

    expect(await screen.findByText('API online')).toBeInTheDocument()
    expect(fetch).toHaveBeenCalledWith('/api/v1/health/live', expect.anything())
  })

  it('shows the API as unreachable when the health check fails', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(null, { status: 502 }))
    vi.spyOn(console, 'error').mockImplementation(() => {})

    render(<App />)

    expect(await screen.findByText('API unreachable')).toBeInTheDocument()
  })
})
