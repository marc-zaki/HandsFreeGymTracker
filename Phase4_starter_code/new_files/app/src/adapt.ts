// Phase IV: content that adapts to the person, from three engine signals.
//  - profile:loaded (engine/profiles.py): who this is, how far they got, their stored gaze heatmap
//  - emotion (engine/face.py, DeepFace): gym-related messages and behaviour by mood
//  - gaze (engine/gaze.py, iris): a heatmap per screen, the most-looked-at region highlighted live,
//    and, next session, the main controls moved to where this person looks most
import type { AppEvent } from './events'
import { profile, REST_S } from './profile'
import { sendProfile } from './sim'
import { h } from './ui'

const frame = () => document.getElementById('frame')!

// A short message across the top of the screen, readable at a glance; one at a time.
let toastTimer = 0
export const toast = (text: string, tone: 'up' | 'calm' | 'info' = 'info', ms = 4500) => {
  frame().querySelector('.mood')?.remove()
  const el = h('div', `mood is-${tone}`, text)
  el.setAttribute('role', 'status')
  frame().append(el)
  clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => el.remove(), ms)
}

// ---------- profile ----------
export const onProfile = (e: Extract<AppEvent, { type: 'profile:loaded' }>) => {
  profile.returning = e.returning
  profile.lastExercise = e.lastExercise
  profile.setsToday = e.setsToday
  profile.heatmap = e.heatmap ?? {}
  if (e.height) profile.height = e.height
  if (e.weight) profile.weight = e.weight
  if (e.lastExercise) profile.exercise = e.lastExercise // progress remembered: the pick screen opens on it
  if (!e.returning) return toast(`New profile for ${e.name}`, 'info')
  const today = e.setsToday ? `${e.setsToday} ${e.setsToday === 1 ? 'set' : 'sets'} today` : `${e.totalSets} sets so far`
  toast(`Welcome back · ${today}${e.lastExercise ? ` · last: ${e.lastExercise}` : ''}`, 'up', 6000)
}

// ---------- emotion ----------
// Each mood gets something that helps the workout, never a judgement of the person.
const moods: Record<string, { text: string; tone: 'up' | 'calm' }> = {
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
export const onEmotion = (label: string) => {
  const m = moods[label]
  if (!m) return // neutral: nothing to change
  // Tired or worried: a longer rest. Frustrated: the app talks less (corrections shown, not spoken).
  if (label === 'sad' || label === 'fear') {
    if (profile.restTotal <= REST_S) {
      profile.restTotal = REST_S + 30
      if (screenNow === '05') profile.restEndsAt += 30_000 // already resting: extend this rest
    }
  }
  profile.calm = label === 'angry' || label === 'disgust' ? true : label === 'happy' ? false : profile.calm
  if (screenNow === '04') return // nothing extra to read mid-set
  if (label === lastMood && Date.now() - moodAt < 20_000) return
  lastMood = label
  moodAt = Date.now()
  toast(m.text, m.tone)
}

// ---------- gaze ----------
const COLS = 3
const ROWS = 4
const counts: Record<string, number[]> = {}
let spot: HTMLElement | null = null
let map: HTMLElement | null = null

const place = (el: HTMLElement, cell: number) => {
  const col = cell % COLS
  const row = Math.floor(cell / COLS)
  Object.assign(el.style, { left: `${(col / COLS) * 100}%`, top: `${(row / ROWS) * 100}%`, width: `${100 / COLS}%`, height: `${100 / ROWS}%` })
}

const drawMap = () => {
  if (!map) return
  const c = counts[screenNow] ?? new Array(COLS * ROWS).fill(0)
  const max = Math.max(1, ...c)
  map.replaceChildren(
    ...c.map((n, i) => {
      const cell = h('span', 'gazemap-cell', n ? String(n) : '')
      cell.style.setProperty('--heat', String(n / max))
      place(cell, i)
      return cell
    }),
  )
}

export const onGaze = (e: Extract<AppEvent, { type: 'gaze' }>) => {
  if (e.cell < 0) {
    // the remote's "heatmap on/off" key
    if (map) {
      map.remove()
      map = null
    } else {
      map = h('div', 'gazemap')
      frame().append(map)
      drawMap()
    }
    return
  }
  const c = (counts[screenNow] ??= new Array(COLS * ROWS).fill(0))
  c[e.cell]++
  const total = c.reduce((a, b) => a + b, 0)
  // Live adaptation: highlight the region looked at most on this screen (after enough samples).
  if (total >= 15) {
    const top = c.indexOf(Math.max(...c))
    if (!spot || !spot.isConnected) {
      spot = h('div', 'gazespot')
      frame().append(spot)
    }
    place(spot, top)
  }
  drawMap()
}

// Called by main.ts on every screen change: save the finished screen's heatmap to the profile and
// apply the stored one (next-session adaptation) to the new screen.
export const onScreen = (id: string, el: HTMLElement) => {
  const prev = counts[screenNow]
  if (prev && profile.name && prev.some(Boolean)) {
    sendProfile({ op: 'update', name: profile.name, heatmap: { [screenNow]: prev } })
    const stored = (profile.heatmap[screenNow] ??= new Array(COLS * ROWS).fill(0))
    prev.forEach((n, i) => (stored[i] += n))
  }
  delete counts[screenNow]
  screenNow = id
  spot?.remove()
  spot = null
  map?.remove()
  map = null
  if (looksTop(id)) el.classList.add('gaze-top')
}

// Next session: if this person looked mostly at the top half of this screen, the gesture pills
// (the main controls) move up there.
export const looksTop = (id: string) => {
  const c = profile.heatmap[id]
  if (!c) return false
  const top = c.slice(0, COLS * 2).reduce((a, b) => a + b, 0)
  const bottom = c.slice(COLS * 2).reduce((a, b) => a + b, 0)
  return top + bottom >= 30 && top > bottom * 1.2
}
