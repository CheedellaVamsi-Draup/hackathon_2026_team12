import { createContext, useContext, useState, type ReactNode } from 'react'
import type { HarvestResult, MappingResult, Sample, ValueResult } from './types'

/** The one source being looked at. Every step reads it and adds its own result, so nothing is asked twice. */
export type Journey = {
  name: string
  url?: string
  need?: string
  place?: string
  /** Set when it is a saved example. */
  example?: string
  harvest?: HarvestResult
  sample?: Sample
  /** Why no sample could be taken. The person then adds a file once. */
  sampleProblem?: string
  mapping?: MappingResult
  /** The approved mapping: source column to our columns. */
  columns?: Record<string, string[]>
  missing?: string[]
  value?: ValueResult
}

type Store = {
  journey: Journey | null
  start: (journey: Journey) => void
  update: (change: Partial<Journey>) => void
  clear: () => void
}

const KEY = 'sourceready-journey-2'
const Context = createContext<Store | null>(null)

function saved(): Journey | null {
  try {
    return JSON.parse(sessionStorage.getItem(KEY) ?? 'null')
  } catch {
    return null
  }
}

function save(journey: Journey | null) {
  try {
    if (journey) sessionStorage.setItem(KEY, JSON.stringify(journey))
    else sessionStorage.removeItem(KEY)
  } catch {
    // Too big to keep after a refresh. It still works until then.
  }
  return journey
}

export function JourneyProvider({ children }: { children: ReactNode }) {
  const [journey, setJourney] = useState<Journey | null>(saved)
  return (
    <Context.Provider
      value={{
        journey,
        start: (next) => setJourney(save(next)),
        update: (change) => setJourney((now) => save({ ...(now ?? { name: 'New source' }), ...change })),
        clear: () => setJourney(save(null)),
      }}
    >
      {children}
    </Context.Provider>
  )
}

// eslint-disable-next-line react/only-export-components
export function useJourney(): Store {
  const store = useContext(Context)
  if (!store) throw new Error('useJourney needs JourneyProvider')
  return store
}
