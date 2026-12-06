import { useEffect, useState } from 'react'
import { fetchLiveStatus } from './api/health'

type ApiState = 'checking' | 'online' | 'offline'

const stateStyles: Record<ApiState, string> = {
  checking: 'bg-slate-100 text-slate-700',
  online: 'bg-emerald-100 text-emerald-800',
  offline: 'bg-red-100 text-red-800',
}

const stateLabels: Record<ApiState, string> = {
  checking: 'Checking API…',
  online: 'API online',
  offline: 'API unreachable',
}

export default function App() {
  const [apiState, setApiState] = useState<ApiState>('checking')

  useEffect(() => {
    const controller = new AbortController()
    fetchLiveStatus(controller.signal)
      .then(() => setApiState('online'))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          console.error(error)
          setApiState('offline')
        }
      })
    return () => controller.abort()
  }, [])

  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col justify-center gap-6 px-6">
      <header>
        <p className="text-sm font-medium tracking-wide text-violet-700">PurpleShield</p>
        <h1 className="mt-1 text-3xl font-semibold text-slate-900">
          Integrated Red &amp; Blue Team validation
        </h1>
        <p className="mt-3 text-slate-600">
          Phase 0 scaffold. Assessments, detection and validation arrive in the next phases.
        </p>
      </header>
      <p
        role="status"
        className={`w-fit rounded-full px-3 py-1 text-sm font-medium ${stateStyles[apiState]}`}
      >
        {stateLabels[apiState]}
      </p>
    </main>
  )
}
