// Shared class strings for buttons, inputs and chips, so every page uses one look.

const BASE = 'inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-full px-5 py-2.5 text-general font-semibold transition duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed'

/** The one main action on a screen: a soft iris-to-violet gradient pill. */
export const PRIMARY = `${BASE} bg-linear-to-r from-primary-500 to-secondary-500 text-surface shadow-mid hover:-translate-y-px hover:shadow-high hover:brightness-105 active:translate-y-0 disabled:translate-y-0 disabled:bg-none disabled:bg-surface-disabled disabled:text-disabled disabled:shadow-none`

/** Every other action: a white pill that tints on hover. */
export const SECONDARY = `${BASE} border border-line bg-surface text-body shadow-low hover:border-primary-200 hover:bg-primary-50 hover:text-action disabled:border-line disabled:bg-surface disabled:text-disabled`

/** Small actions inside rows and cards. */
export const SMALL = 'inline-flex items-center gap-1 rounded-full border border-line bg-surface px-3 py-1 text-small font-medium text-body transition hover:border-primary-200 hover:bg-primary-50 hover:text-action'

/** Text inputs and selects. */
export const INPUT = 'mt-1.5 w-full rounded-md border border-line bg-surface px-3.5 py-2.5 text-general text-body shadow-low outline-none transition placeholder:text-disabled focus:border-focus focus:ring-4 focus:ring-primary-100'

/** A selectable chip, such as a saved example. */
export function chip(active: boolean): string {
  return `inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-small font-medium transition ${
    active
      ? 'border-primary-300 bg-primary-50 text-action shadow-low'
      : 'border-line bg-surface text-body hover:border-primary-200 hover:bg-primary-50 hover:text-action'
  }`
}
