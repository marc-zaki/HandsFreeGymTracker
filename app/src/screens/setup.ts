import { ChevronDown, ChevronUp, CircleAlert, Smartphone, ThumbsDown, ThumbsUp } from 'lucide'
import type { Screen } from '../main'
import { cursorOver, heatCursor } from '../cursor'
import { profile } from '../profile'
import { gesturePill, h, icon, micOrb, setFrame, speak } from '../ui'

// 01 · Setup and 01b · Not understood. One question at a time; the value that will be saved is the
// largest thing on screen so a mishearing ("forty" as "fourteen") is caught first.
// Name: confirmed from the paired phone (or spoken). Height and weight: a hands-free number picker,
// point at the up or down arrow and thumbs up; spoken numbers can set it too once voice is real (a later phase).
type Step = {
  key: 'name' | 'height' | 'weight'
  label: string
  ask: string
  retry: string
  unit: string
  demo: string // what the simulator "hears"
  min?: number
  max?: number
  by?: number
  start?: number // where the picker begins
}

const steps: Step[] = [
  { key: 'name', label: 'Name', ask: "What's your name?", retry: 'Just say your first name.', unit: '', demo: 'Marc' },
  { key: 'height', label: 'Height', ask: 'How tall are you?', retry: 'Just say the number, in centimetres.', unit: 'cm', demo: '178', min: 120, max: 220, by: 1, start: 170 },
  { key: 'weight', label: 'Weight', ask: 'What do you weigh?', retry: 'Just say the number, in kilos.', unit: 'kg', demo: '74.5', min: 35, max: 200, by: 0.5, start: 70 },
]

const MAX_TRIES = 3

// Pointing at the picker arrows: how fast the number moves. Tune here.
const DWELL_MS = 600 // the cursor must stay on an arrow this long before the number moves at all
const REPEAT_MS = 450 // then it steps this often
const FAST_AFTER = 5 // after this many steps in a row (about 3 s of holding)...
const FAST_BY = 3 // ...each step is this many times bigger
const STAY_MARGIN = 40 // once on an arrow, the cursor may drift this many px off it without letting go

export const setup = (go: (id: string) => void): Screen => {
  const el = h('section', 'screen near setup')
  const orb = micOrb()
  const bar = h('div', 'stepbar')
  const top = h('header', 'topbar')
  top.append(bar, orb.el)
  const body = h('div', 'setup-body')
  el.append(top, body)

  let i = 0
  let misses = 0
  let value = '' // pending value awaiting confirmation
  let mode: 'ask' | 'confirm' | 'error' | 'picker' | 'done' = 'ask'

  const step = () => steps[i]
  const fmt = (v: string) => (step().unit ? String(Number(v)) : v)

  const drawBar = () => {
    bar.replaceChildren(
      ...steps.map((s, n) => {
        const seg = h('span', n < i ? 'seg is-done' : n === i ? 'seg is-current' : 'seg')
        seg.title = s.label
        return seg
      }),
    )
    bar.setAttribute('aria-label', `Step ${i + 1} of ${steps.length}: ${step().label}`)
  }

  const valueRow = (v: string, cls = '') => {
    const row = h('p', `t-value fit ${cls}`)
    row.style.setProperty('--chars', String(v.length + step().unit.length * 0.6))
    row.append(document.createTextNode(fmt(v)))
    if (step().unit) row.append(h('span', 'unit', step().unit))
    return row
  }

  const ask = (say = true) => {
    mode = 'ask'
    value = ''
    drawBar()
    if (step().min) return picker() // numbers are set by hand
    setFrame('listening')
    body.replaceChildren(h('h1', 't-title', step().ask), h('p', 't-body muted hint', 'Say it out loud'))
    if (say) speak(step().ask, orb)
    else orb.set('listening')
  }

  const confirm = (v: string, confidence: number, source: 'voice' | 'phone' = 'voice') => {
    mode = 'confirm'
    value = v
    const unsure = confidence < 0.85
    setFrame(unsure ? 'adjust' : 'listening')
    const meta = h('p', `t-body meta ${unsure ? 'is-unsure' : ''}`)
    if (source === 'phone') meta.append(icon(Smartphone, 'icon-inline'), document.createTextNode('From your phone'))
    else meta.textContent = `${Math.round(confidence * 100)}% match`
    const pills = h('div', 'pills')
    pills.append(gesturePill(ThumbsUp, 'Yes', 'thumbsUp'), gesturePill(ThumbsDown, 'No', 'thumbsDown'))
    body.replaceChildren(h('h1', 't-title', step().ask), valueRow(v), meta, pills)
    // Below 85% the app reads the value back before it is confirmed.
    if (unsure) speak([fmt(v), step().unit === 'kg' ? 'kilos, right?' : step().unit === 'cm' ? 'centimetres, right?' : 'right?'], orb)
    else orb.set('listening')
  }

  const miss = () => {
    misses++
    if (misses >= MAX_TRIES) return picker()
    mode = 'error'
    setFrame('fault')
    orb.set('error')
    const card = h('div', 'card is-error')
    card.append(icon(CircleAlert, 'card-icon'), h('p', 't-body', step().retry))
    body.replaceChildren(
      h('h1', 't-title', step().ask),
      card,
      h('p', 't-body muted tries', `Try ${misses + 1} of ${MAX_TRIES}`),
    )
    // Red for 1.2 s, then listen again (Phase I interaction states).
    setTimeout(() => {
      if (mode !== 'error') return
      speak(["I didn't catch that.", step().retry], orb).then(() => setFrame('listening'))
    }, 1200)
  }

  // The hands-free number picker: point at the arrows, thumbs up when it is right. Holding long
  // enough speeds up, so 170 to 190 is not twenty steps (see the constants at the top).
  // Pointing at a target: the hand cursor over the up or down box. Held there, the number repeats,
  // and speeds up the longer you hold. Leaving the box stops it.
  let targets: { up: HTMLElement; down: HTMLElement } | null = null
  let hover = { dir: 0, since: 0, last: 0, steps: 0 }

  const pointing = (now: number) => {
    if (!targets) return
    // Hysteresis: easy to stay on an arrow once you are on it, so a shaky hand does not flicker.
    const over = (t: HTMLElement, d: number) => cursorOver(t, hover.dir === d ? STAY_MARGIN : 0)
    const dir = over(targets.up, 1) ? 1 : over(targets.down, -1) ? -1 : 0
    targets.up.classList.toggle('is-hot', dir === 1)
    targets.down.classList.toggle('is-hot', dir === -1)
    heatCursor(dir !== 0)
    if (dir !== hover.dir) hover = { dir, since: now, last: now, steps: 0 }
    else if (dir && now - hover.since > DWELL_MS && now - hover.last > REPEAT_MS) {
      hover.last = now
      nudge(dir as 1 | -1, hover.steps++ >= FAST_AFTER ? FAST_BY : 1)
    }
  }

  const picker = () => {
    const s = step()
    if (!s.min) return confirm(profile.name || s.demo, 1, 'phone')
    mode = 'picker'
    value = String(profile[s.key as 'height' | 'weight'] || s.start)
    setFrame('adjust')
    orb.set('idle')
    const up = h('div', 'target')
    up.append(icon(ChevronUp, 'target-icon'))
    const down = h('div', 'target')
    down.append(icon(ChevronDown, 'target-icon'))
    const col = h('div', 'picker')
    col.append(up, valueRow(value, 'picker-value'), down)
    targets = { up, down }
    hover = { dir: 0, since: 0, last: 0, steps: 0 }
    const pills = h('div', 'pills')
    pills.append(gesturePill(ThumbsUp, 'Pick', 'thumbsUp'))
    body.replaceChildren(h('h1', 't-title', `Your ${s.label.toLowerCase()}`), col, h('p', 't-body muted', 'Point at the arrows'), pills)
    speak([s.ask, 'Point at the arrows. Thumbs up when it is right.'], orb).then(() => orb.set('idle'))
  }

  const setValue = (n: number) => {
    const s = step()
    value = String(Math.min(s.max!, Math.max(s.min!, n)))
    body.querySelector('.picker-value')?.replaceWith(valueRow(value, 'picker-value'))
  }

  const nudge = (dir: 1 | -1, times = 1) => {
    setValue(Number(value) + dir * step().by! * times)
  }

  const accept = () => {
    mode = 'done'
    const s = step()
    profile[s.key === 'name' ? 'name' : s.key] = (s.key === 'name' ? value : Number(value)) as never
    setFrame('ready')
    body.querySelector('.pill')?.classList.add('is-confirmed')
    setTimeout(() => {
      i++
      misses = 0
      if (i < steps.length) ask()
      else go('02')
    }, 650)
  }

  const reject = () => ask()

  const back = () => {
    if (i === 0) return ask()
    i--
    misses = 0
    ask()
  }

  // The name already came from the paired phone: confirm it rather than ask again.
  drawBar()
  if (profile.name) confirm(profile.name, 1, 'phone')
  else ask()

  return {
    el,
    handle(e) {
      if (mode === 'done') return
      if (e.type === 'hand') return void (mode === 'picker' && pointing(Date.now()))
      const listening = orb.state === 'listening'
      // A spoken number sets the picker (voice is a later phase; the remote's answer keys do this today).
      if (e.type === 'voice:answer' && mode === 'picker') {
        const n = Number(e.text === 'demo' ? step().demo : e.text.trim())
        if (Number.isFinite(n) && e.confidence >= 0.6) setValue(n)
        return
      }
      if (e.type === 'voice:answer' && listening) {
        const heard = e.text === 'demo' ? step().demo : e.text.trim()
        const s = step()
        const n = Number(heard)
        const valid = s.min ? Number.isFinite(n) && n >= s.min && n <= s.max! : heard.length > 0
        if (e.confidence < 0.6 || !valid) return miss()
        return confirm(heard, e.confidence)
      }
      if (mode === 'confirm' || mode === 'picker') {
        if ((e.type === 'voice' && e.cmd === 'yes' && listening) || (e.type === 'gesture' && (e.g === 'thumbsUp' || e.g === 'point')))
          return accept()
      }
      if (mode === 'confirm') {
        if ((e.type === 'voice' && e.cmd === 'no' && listening) || (e.type === 'gesture' && e.g === 'thumbsDown')) return reject()
      }
      if (mode === 'picker' && e.type === 'gesture') {
        if (e.g === 'swipeU') nudge(1)
        if (e.g === 'swipeD') nudge(-1)
      }
      if ((e.type === 'voice' && e.cmd === 'back' && listening) || (e.type === 'gesture' && e.g === 'palm')) back()
    },
    leave: () => window.speechSynthesis?.cancel(),
  }
}
