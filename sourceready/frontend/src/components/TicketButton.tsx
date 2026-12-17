import { useMutation } from '@tanstack/react-query'
import { ExternalLink, LoaderCircle, Ticket } from 'lucide-react'
import { api } from '../lib/api'
import { useJourney, type Journey } from '../lib/journey'
import { PRIMARY } from './buttons'

/** What the engineers need to know before the mapping. */
function about(j: Journey): string[] {
  const h = j.harvest
  const people = j.people?.people ? `${j.people.about ? 'about ' : j.people.at_least ? 'at least ' : ''}${j.people.people.toLocaleString('en-US')}` : null
  return [
    j.url && `Source: ${j.url}`,
    h?.who && `Who is in it: ${h.who}`,
    people && `How many people: ${people}. ${j.people!.note}`,
    h?.route && `How to collect it: ${h.route.title}`,
    h?.route?.link && `Link to collect: ${h.route.link}`,
    h?.needs_approval && 'Someone must approve collecting it first, because the site asks bots not to.',
  ].filter(Boolean) as string[]
}

/** Creates the Jira ticket once. After that it links to it. */
export function TicketButton({ className = '' }: { className?: string }) {
  const { journey, update } = useJourney()
  const create = useMutation({
    mutationFn: async () => {
      const ticket = await api.createTicket({ approval: journey!.approval!, about: about(journey!) })
      if (!ticket.key) window.open(ticket.url, '_blank')
      return ticket
    },
    onSuccess: (ticket) => update({ ticket }),
  })
  if (!journey?.approval) return null
  if (journey.ticket?.key)
    return (
      <a href={journey.ticket.url} target="_blank" rel="noreferrer" className={`${PRIMARY} ${className}`}>
        <ExternalLink size={15} aria-hidden /> Open {journey.ticket.key} in Jira
      </a>
    )
  if (journey.ticket)
    return (
      <span className={`inline-flex flex-wrap items-center gap-3 ${className}`}>
        <span role="status" className="text-small text-muted">Everything is filled in. Press Create in Jira.</span>
        <a href={journey.ticket.url} target="_blank" rel="noreferrer" className={PRIMARY}><ExternalLink size={15} aria-hidden /> Open the ticket in Jira</a>
      </span>
    )
  return (
    <span className={`inline-flex flex-wrap items-center gap-3 ${className}`}>
      <button type="button" className={PRIMARY} disabled={create.isPending} onClick={() => create.mutate()}>
        {create.isPending ? <LoaderCircle size={16} className="animate-spin" aria-hidden /> : <Ticket size={16} aria-hidden />} Create Jira ticket
      </button>
      <span role="status" className={`text-small ${create.error ? 'text-error-600' : ''}`}>
        {create.error?.message}
      </span>
    </span>
  )
}
