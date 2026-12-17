// Shared class strings for buttons, inputs and chips, so every page uses one look.

const BASE = 'inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md px-3.5 py-2 text-general font-medium transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed'

/** The one main action on a screen: solid indigo. */
export const PRIMARY = `${BASE} bg-action text-surface shadow-low hover:bg-action-hover disabled:bg-surface-disabled disabled:text-disabled disabled:shadow-none`

/** Every other action: white with a border. */
export const SECONDARY = `${BASE} border border-line bg-surface text-heading shadow-low hover:border-neutral-300 hover:bg-neutral-50 disabled:bg-surface disabled:text-disabled`

/** Small actions inside rows and cards. */
export const SMALL = 'inline-flex items-center gap-1 rounded-md border border-line bg-surface px-2.5 py-1 text-small font-medium text-body transition-colors hover:border-neutral-300 hover:bg-neutral-50 hover:text-heading'

/** Text inputs. Choices use the searchable Combobox instead of a native select. */
export const INPUT = 'mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-general text-heading outline-none transition placeholder:text-disabled hover:border-neutral-300 focus:border-focus focus:ring-2 focus:ring-primary-100'

/** A selectable filter chip, such as a saved example. */
export function chip(active: boolean): string {
  return `inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-small font-medium transition-colors ${
    active
      ? 'border-primary-300 bg-primary-50 text-primary-700'
      : 'border-line bg-surface text-body hover:border-neutral-300 hover:bg-neutral-50 hover:text-heading'
  }`
}
