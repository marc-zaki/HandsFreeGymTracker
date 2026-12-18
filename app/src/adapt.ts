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
    if (e.type !== 'profile:loaded') return
    memory.loaded = true
    memory.returning = e.returning
    memory.lastScreen = e.lastScreen ?? ''
    memory.setsToday = e.setsToday
    memory.totalSets = e.totalSets
    memory.totalReps = e.totalReps
    memory.heatmap = e.heatmap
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
