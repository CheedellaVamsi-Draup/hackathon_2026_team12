import { useState } from 'react'

// Put the Draup logo at frontend/public/draup-logo.svg. Until it is there, a text wordmark shows.
export default function Logo() {
  const [missing, setMissing] = useState(false)

  if (missing) {
    return <span className="text-h2 font-semibold tracking-tight text-heading">draup</span>
  }
  return (
    <img src="/draup-logo.svg" alt="Draup" className="h-5 w-auto" onError={() => setMissing(true)} />
  )
}
