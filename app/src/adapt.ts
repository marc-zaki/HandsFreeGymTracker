import { on, type Emotion, type ProfileLoaded } from './events'
import { exercises } from './exercises'
import { profile, REST_S } from './profile'
import { h } from './ui'

// The context service, profile part (Phase IV, scenario 1): what the app does differently
// depending on WHO is logged in. engine/profiles.py sends `profile:loaded` after login; this file
// remembers it and answers three questions for the screens:
//   - can setup be skipped?      (a returning user already has a height and weight)
//   - what does the greeting say? (back mid-workout today: "Set 3 of squats")
//   - which exercise does the picker open on? (the last one they did: profile.exercise)
// Shahd (emotion) and Susanna (gaze) add their own functions below for their parts.

export const memory = {
  loaded: false,
  returning: false,
  lastScreen: '',
  setsToday: 0,
  totalSets: 0,
  totalReps: 0,
  heatmap: {} as ProfileLoaded['heatmap'],
}

let waiting: (() => void)[] = []

export const initAdapt = () =>
  on((e) => {
    if (e.type === 'emotion') return onEmotion(e.label)
    if (e.type === 'gaze') return onGaze(e.cell)
    if (e.type === 'heatmap') return toggleHeat()
    if (e.type !== 'profile:loaded') return
    memory.loaded = true
    memory.returning = e.returning
    memory.lastScreen = e.lastScreen ?? ''
    memory.setsToday = e.setsToday
    memory.totalSets = e.totalSets
    memory.totalReps = e.totalReps
    memory.heatmap = e.heatmap
    applyLayout()
    if (e.height) profile.height = e.height
    if (e.weight) profile.weight = e.weight
    if (e.lastExercise) profile.exercise = e.lastExercise // the picker opens on it
    waiting.forEach((w) => w())
    waiting = []
  })

// Called at login: forget the last person's profile before the new one arrives.
export const forgetProfile = () => {
  memory.loaded = false
  memory.returning = false
  memory.lastScreen = ''
  memory.setsToday = 0
  memory.totalSets = 0
  memory.totalReps = 0
  memory.heatmap = {}
  session = {}
  applyLayout()
  profile.calm = false
  profile.restTotal = 0
}

// Resolves when the profile has arrived, or after `ms` (no engine running: carry on normally).
export const whenLoaded = (ms: number) =>
  new Promise<void>((resolve) => {
    if (memory.loaded) return resolve()
    const t = setTimeout(resolve, ms)
    waiting.push(() => {
      clearTimeout(t)
      resolve()
    })
  })

// A returning user already gave a height and weight: skip voice setup.
export const skipSetup = () => memory.loaded && profile.height > 0 && profile.weight > 0

// Back during a workout today (their last screen was not the saved-workout screen)?
const midWorkout = () => memory.setsToday > 0 && !['', '00', '01', 'end'].includes(memory.lastScreen)

// Extra lines for the greeting, chosen from the person's history.
export const welcomeLines = (): string[] => {
  if (!memory.loaded) return []
  const name = exercises.find((x) => x.id === profile.exercise)?.name.toLowerCase()
  if (midWorkout() && name) return [`You were on set ${memory.setsToday + 1} of ${name}.`]
  if (memory.totalSets > 0) return [`${memory.totalSets} sets logged so far.`]
  return []
}

// ---------- emotion (Shahd) ----------
const frame = () => document.getElementById('frame')!

let toastTimer = 0
export const toast = (text: string, tone: 'up' | 'calm' | 'info' = 'info', ms = 4500) => {
  frame().querySelector('.mood')?.remove()
  const el = h('div', `mood is-${tone}`, text)
  el.setAttribute('role', 'status')
  frame().append(el)
  clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => el.remove(), ms)
}

const moods: Partial<Record<Emotion, { text: string; tone: 'up' | 'calm' }>> = {
  happy: { text: 'Feeling strong? Try +2.5 kg next set', tone: 'up' },
  surprise: { text: 'Nice! Keep that energy', tone: 'up' },
  sad: { text: "You showed up. That's the hard part · +30 s rest", tone: 'calm' },
  fear: { text: 'Breathe. Good form beats heavy weight · +30 s rest', tone: 'calm' },
  angry: { text: 'Easy. One clean rep at a time', tone: 'calm' },
  disgust: { text: 'Tough one. Two more good reps', tone: 'calm' },
}

let lastMood = ''
let moodAt = 0
let screenNow = ''

export const setAdaptScreen = (id: string) => {
  screenNow = id
  onScreen()
}

export const onEmotion = (label: Emotion) => {
  const m = moods[label]
  if (!m) return // neutral: nothing to change
  if (label === 'sad' || label === 'fear') {
    if (profile.restTotal <= REST_S) {
      profile.restTotal = REST_S + 30
      if (screenNow === '05') profile.restEndsAt += 30_000 // already resting: extend this rest
    }
  }
  profile.calm = label === 'angry' || label === 'disgust' ? true : label === 'happy' ? false : profile.calm
  if (screenNow === '04') return // keep live set free of extra banner text
  if (label === lastMood && Date.now() - moodAt < 20_000) return
  lastMood = label
  moodAt = Date.now()
  toast(m.text, m.tone)
}

// ---------- gaze (Susanna) ----------
// engine/gaze.py sends `gaze {cell}` (cell = row*3 + col on a 3 x 4 grid over the screen).
// Three things use it:
//   - live: a dashed box sits on the cell looked at most in the last ~3 s (the last 30 gaze events)
//   - heatmap: key 7 on the remote shows this screen's counts (saved profile + this session) as a grid
//   - adaptive layout: if a user's saved heatmap for a screen is mostly in the top half, that
//     screen's controls move up to where they look (body class `looks-top`, see styles.css); it then
//     follows the last ~3 s live: up at 70% of looks in the top half, back down at 30%
const COLS = 3
const ROWS = 4
const RECENT = 30
const TOP_SHARE = 0.6 // share of looks in the top two rows that counts as "looks at the top"
const MIN_LOOKS = 20 // fewer saved looks than this: not enough to adapt, keep the default layout
// Live switch over the last RECENT looks (~3 s), with hysteresis so the layout does not flicker.
const LIVE_UP = 0.7
const LIVE_DOWN = 0.3

let session: Record<string, number[]> = {} // this session's counts per screen (the engine saves them too)
let recent: number[] = []
let heatOn = false
let liveTop: boolean | null = null // null: no live verdict yet on this screen, use the saved history

const counts = (screen: string) => {
  const saved = memory.heatmap[screen] ?? []
  const now = session[screen] ?? []
  return Array.from({ length: COLS * ROWS }, (_, i) => (saved[i] ?? 0) + (now[i] ?? 0))
}

// From saved history: where the layout starts when a screen opens.
export const looksTop = (screen: string) => {
  const c = memory.heatmap[screen] ?? []
  const total = c.reduce((a, b) => a + b, 0)
  const top = c.slice(0, 2 * COLS).reduce((a, b) => a + b, 0)
  return total >= MIN_LOOKS && top / total >= TOP_SHARE
}

const applyLayout = () => document.body.classList.toggle('looks-top', liveTop ?? looksTop(screenNow))

const place = (el: HTMLElement, cell: number) => {
  el.style.left = `${((cell % COLS) / COLS) * 100}%`
  el.style.top = `${(Math.floor(cell / COLS) / ROWS) * 100}%`
}

const drawBox = () => {
  frame().querySelector('.gazebox')?.remove()
  if (!recent.length || screenNow === '04') return // nothing extra on screen during a set
  const tally = new Map<number, number>()
  recent.forEach((c) => tally.set(c, (tally.get(c) ?? 0) + 1))
  const [cell] = [...tally].sort((a, b) => b[1] - a[1])[0]
  const box = h('div', 'gazebox')
  box.setAttribute('aria-hidden', 'true')
  place(box, cell)
  frame().append(box)
}

const drawHeat = () => {
  frame().querySelector('.heat')?.remove()
  if (!heatOn) return
  const c = counts(screenNow)
  const max = Math.max(1, ...c)
  const grid = h('div', 'heat')
  grid.setAttribute('aria-label', 'Gaze heatmap')
  c.forEach((n) => {
    const cell = h('span', 'heat-cell', n ? String(n) : '')
    cell.style.setProperty('--a', String(n / max))
    grid.append(cell)
  })
  frame().append(grid)
}

export const onGaze = (cell: number) => {
  if (!Number.isInteger(cell) || cell < 0 || cell >= COLS * ROWS) return
  ;(session[screenNow] ??= Array(COLS * ROWS).fill(0))[cell]++
  recent = [...recent, cell].slice(-RECENT)
  if (recent.length === RECENT) {
    const share = recent.filter((c) => c < 2 * COLS).length / RECENT
    if (share >= LIVE_UP) liveTop = true
    else if (share <= LIVE_DOWN) liveTop = false
    applyLayout()
  }
  drawBox()
  if (heatOn) drawHeat()
}

export const toggleHeat = () => {
  heatOn = !heatOn
  drawHeat()
}

// New screen: main.ts replaces the frame's children right after this, so redraw once it has.
const onScreen = () => {
  recent = []
  liveTop = null
  applyLayout()
  queueMicrotask(drawHeat)
}
