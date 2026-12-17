import { API, APP } from './config.js'

const VERDICTS = {
  easy: ['Yes, we can harvest it', 'good'],
  medium: ['Yes, but it needs more work', 'warn'],
  blocked: ['No, we need permission', 'bad'],
  wrong_page: ['This page is not a list of people', ''],
  unknown: ['We could not check it', ''],
}
const MARKS = { pass: ['✓', 'good', 'Pass'], warn: ['!', 'warn', 'Warning'], fail: ['✕', 'bad', 'Fail'], not_checked: ['–', '', 'Not checked'] }
const $ = (id) => document.getElementById(id)
const answers = new Map() // link -> {result} | {error} | {started}
let link = null // the page the person is on

/** Text only. What sites and the AI say is never read as HTML. */
function el(tag, { text, cls, ...rest } = {}, ...children) {
  const node = Object.assign(document.createElement(tag), rest)
  if (text != null) node.textContent = text
  if (cls) node.className = cls
  node.append(...children.filter(Boolean))
  return node
}

const card = (title, ...children) => el('section', { cls: 'card' }, title && el('h2', { text: title }), ...children)

function showResult(r) {
  const [label, tone] = VERDICTS[r.result] ?? VERDICTS.unknown
  const verdict = r.already_collected ? ['Draup already collects this', 'good'] : r.result === 'easy' && r.needs_approval ? ['Yes, once someone approves it', 'warn'] : [label, tone]
  const facts = r.facts.filter((f) => f.label !== 'List found at')
  const open = el('a', { cls: 'button primary', text: 'See the full check', href: `${APP}/harvest?${new URLSearchParams({ url: r.url, from: 'extension' })}`, target: '_blank', rel: 'noreferrer' })
  const again = el('button', { cls: 'secondary', type: 'button', text: 'Check again', onclick: () => check(r.url, true) })
  return [
    card(null, el('span', { cls: `verdict ${verdict[1]}`, text: verdict[0] }), r.who && el('p', { cls: 'strong', text: r.who }), el('p', { text: r.reason }),
      r.similar_to && el('p', { cls: 'muted', text: `Similar to ${r.similar_to}, which Draup already collects.` })),
    r.route && card('Best way to get it', el('p', { cls: 'strong', text: r.route.title }),
      el('ol', { cls: 'steps' }, ...r.route.steps.filter((s) => !/column mapping/i.test(s)).map((s, i) => el('li', {}, el('b', { text: i + 1 }), el('span', { text: s }))))),
    facts.length > 0 && card('Size and effort', el('dl', { cls: 'facts' }, ...facts.map((f) => el('div', {}, el('dt', { cls: 'small muted', text: f.label }), el('dd', { text: f.value }))))),
    r.fields.length > 0 && card('Fields we saw', el('ul', { cls: 'tags' }, ...r.fields.map((f) => el('li', { text: f.label })))),
    r.alternatives.length > 0 && card('Other ways to get this data', ...r.alternatives.filter((a) => /^https?:\/\//i.test(a.url)).map((a) =>
      el('p', {}, el('a', { text: a.name, href: a.url, target: '_blank', rel: 'noreferrer' }), el('span', { cls: 'small muted', text: ` ${a.why}` })))),
    card('What we checked', el('ul', { cls: 'checks' }, ...r.checks.map((c) => {
      const [sign, cls, name] = MARKS[c.status]
      return el('li', {}, el('span', { cls: `mark ${cls}`, text: sign, title: name, ariaLabel: name, role: 'img' }), el('div', {}, el('p', { cls: 'strong', text: c.name }), el('p', { text: c.detail })))
    }))),
    card(null, open, again),
  ].filter(Boolean)
}

function showWaiting(started) {
  const seconds = Math.round((Date.now() - started) / 1000)
  return [card('Checking this page', el('div', { cls: 'bar' }, el('div')),
    el('p', { text: 'Reading the site’s rules, opening a few pages and looking for a file or an API.' }),
    el('p', { cls: 'small muted', text: `${seconds} sec so far. It usually takes 10 to 60.` }))]
}

function show() {
  const found = link && answers.get(link)
  const site = link ? new URL(link) : null
  $('site').textContent = site ? site.hostname.replace(/^www\./, '') : 'No website open'
  $('address').textContent = link ?? 'Open a website in this window to check it.'
  $('check').disabled = !link || !!found?.started
  $('check').hidden = !!found?.result
  $('check').textContent = found?.started ? 'Checking…' : found?.error ? 'Try again' : 'Check this page'
  $('answer').replaceChildren(...(found?.started ? showWaiting(found.started) : found?.error ? [card(null, el('p', { text: found.error }))] : found?.result ? showResult(found.result) : []))
}

/** The backend gives its kept answer for a link it knows. fresh opens the site again. */
async function check(url, fresh = false) {
  answers.set(url, { started: Date.now() })
  show()
  const clock = setInterval(() => link === url && show(), 1000)
  try {
    const res = await fetch(`${API}/api/harvestability`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url, fresh }) })
    const body = await res.json().catch(() => null)
    if (!res.ok) throw new Error(typeof body?.detail === 'string' ? body.detail : 'The check did not work. Try again.')
    answers.set(url, { result: body })
    // Kept until Chrome closes, so closing the panel doesn't lose it.
    chrome.storage.session.set({ [url]: body }).catch(() => {})
  } catch (e) {
    answers.set(url, { error: e instanceof TypeError ? 'SourceReady is not running. Start it with "make backend", then try again.' : e.message })
  } finally {
    clearInterval(clock)
  }
  show()
}

async function follow() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true })
  const address = tab?.url?.split('#')[0] ?? ''
  link = /^https?:\/\//.test(address) ? address : null
  show()
}

$('check').addEventListener('click', () => link && check(link))
chrome.tabs.onActivated.addListener(follow)
chrome.tabs.onUpdated.addListener((_, change) => change.url && follow())
for (const [url, result] of Object.entries(await chrome.storage.session.get())) answers.set(url, { result })
follow()
