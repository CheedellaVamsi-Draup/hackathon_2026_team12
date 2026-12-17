import { Sparkle } from 'lucide-react'
import { Panel } from '../components/ui'

// Placeholder for the hackathon's agent screen: its live trace and results go here.
export default function AgentPage() {
  return (
    <div className="space-y-6">
      <h1 className="text-h2 font-semibold text-heading">Agent</h1>
      <Panel className="flex flex-col items-center gap-3 px-4 py-16 text-center">
        <span className="flex size-12 items-center justify-center rounded-full bg-information-50 text-information-500">
          <Sparkle size={24} />
        </span>
        <h2 className="text-h3 font-medium text-heading">Agent workspace</h2>
        <p className="max-w-md text-muted">
          The agent's steps, tool calls and results will show here once the agent loop is wired in.
        </p>
      </Panel>
    </div>
  )
}
