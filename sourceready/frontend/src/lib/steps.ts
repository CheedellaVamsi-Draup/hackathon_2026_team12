import { ArrowRightLeft, Gavel, Radar, ScanSearch, type LucideIcon } from 'lucide-react'

/** The four steps one source goes through, in order. */
export const STEPS: { label: string; hint: string; to: string; icon: LucideIcon }[] = [
  { label: 'Find a source', hint: 'From a gap or a known source', to: '/', icon: Radar },
  { label: 'Collection check', hint: 'Can we get the data?', to: '/harvest', icon: ScanSearch },
  { label: 'Column mapping', hint: 'Where each column goes', to: '/mapping', icon: ArrowRightLeft },
  { label: 'Decision', hint: 'Add it, wait, or skip', to: '/decision', icon: Gavel },
]
