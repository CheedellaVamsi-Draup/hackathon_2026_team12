import { ArrowRightLeft, Gavel, Radar, ScanSearch, TrendingUp, type LucideIcon } from 'lucide-react'

/** The five steps one source goes through, in order. */
export const STEPS: { label: string; hint: string; to: string; icon: LucideIcon }[] = [
  { label: 'Find a source', hint: 'Who you need, and where', to: '/', icon: Radar },
  { label: 'Harvestability', hint: 'Can we collect it?', to: '/harvest', icon: ScanSearch },
  { label: 'Column mapping', hint: 'Where each column goes', to: '/mapping', icon: ArrowRightLeft },
  { label: 'Value addition', hint: 'What is new for Draup', to: '/value', icon: TrendingUp },
  { label: 'Decision', hint: 'Add it, maybe or skip', to: '/decision', icon: Gavel },
]
