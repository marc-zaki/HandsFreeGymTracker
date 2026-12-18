import { createElement, type IconNode, Mic, MicOff, Volume2, LoaderCircle } from 'lucide'
import { emit, type Gesture } from './events'
import { reportMute } from './sim'
import voiceLines from './voice-lines.json'

// Each colour has one meaning across the app; the frame border repeats it (Phase I §1.4).
export type FrameState = 'idle' | 'ready' | 'adjust' | 'fault' | 'listening' | 'speaking'

const frame = () => document.getElementById('frame')!
export const setFrame = (s: FrameState) => (frame().dataset.state = s)

export const h = <K extends keyof HTMLElementTagNameMap>(tag: K, cls = '', text = '') => {
  const el = document.createElement(tag)
  if (cls) el.className = cls
  if (text) el.textContent = text
  return el
}

export const icon = (node: IconNode, cls = 'icon') => {
  const svg = createElement(node)
  svg.setAttribute('class', cls)
  svg.setAttribute('aria-hidden', 'true')
  return svg
}

// Microphone orb: whose turn it is. Cyan = listening, blue = app speaking (mic closed).
export type OrbState = 'idle' | 'listening' | 'processing' | 'speaking' | 'error'
const orbIcons: Record<OrbState, IconNode> = {
  idle: MicOff,
  listening: Mic,
  processing: LoaderCircle,
  speaking: Volume2,
  error: Mic,
}
const orbLabels: Record<OrbState, string> = {
  idle: 'Microphone off',
  listening: 'Listening',
  processing: 'Working it out',
  speaking: 'Speaking, microphone closed',
  error: 'Not understood',
}

export const micOrb = () => {
  const el = h('div', 'orb')
  el.setAttribute('role', 'status')
  let state: OrbState = 'idle'
  const set = (s: OrbState) => {
    if ((s === 'speaking') !== (state === 'speaking')) reportMute(s === 'speaking')
    state = s
    el.dataset.state = s
    el.setAttribute('aria-label', orbLabels[s])
    el.replaceChildren(icon(orbIcons[s], 'orb-icon'))
  }
  set('idle')
  return { el, set, get state() { return state } }
}

let stopSpeaking: (() => void) | null = null
let log = (_: string) => {}
export const setLog = (fn: (msg: string) => void) => (log = fn)

// All sound goes through ONE <audio> element, unlocked by the "Tap to turn on sound" tap. iOS
// treats it as media (like YouTube), so it is heard; the browser's own speech is muted on iOS.
// Voice lines are pre-recorded by `npm run voice` (macOS `say`) into public/voice/.
const player = new Audio()
let queue: string[] = []
let afterQueue: (() => void) | null = null

const playNext = () => {
  const src = queue.shift()
  if (!src) {
    const fn = afterQueue
    afterQueue = null
    return fn?.()
  }
  player.src = src
  player.play().catch((e) => {
    log(`play blocked ${e}`)
    playNext()
  })
}
player.onended = playNext

const play = (srcs: string[], onEnd?: () => void) => {
  const prev = afterQueue
  afterQueue = null
  prev?.()
  queue = [...srcs]
  afterQueue = onEnd ?? null
  playNext()
}

const slug = (t: string) => t.toLowerCase().replace(/[^a-z0-9.]+/g, '-').replace(/^-|-$/g, '')
const recorded = new Set(voiceLines.map(slug))
// Lines recorded at run time by the engine (a new person's name at login).
export const addRecorded = (lines: string[]) => lines.forEach((l) => recorded.add(slug(l)))
const clip = (part: string) => (part.startsWith('tone:') ? toneUrl(Number(part.slice(5))) : recorded.has(slug(part)) ? `/voice/${slug(part)}.mp3` : null)

// A voice command interrupts the app's speech (barge-in). Keeping the app from hearing itself
// is the speech engine's job; the UI only needs the mic open again.
export const bargeIn = () => {
  queue = []
  player.pause()
  window.speechSynthesis?.cancel()
  stopSpeaking?.()
}

// Speak and show at once. Parts are played in order ('tone:880' is a chime). Resolves when done.
export const speak = (text: string | string[], orb?: ReturnType<typeof micOrb>) =>
  new Promise<void>((resolve) => {
    stopSpeaking?.()
    orb?.set('speaking')
    let finished = false
    const done = () => {
      if (finished) return
      finished = true
      if (stopSpeaking === done) stopSpeaking = null
      orb?.set('listening')
      resolve()
    }
    stopSpeaking = done
    const parts = Array.isArray(text) ? text : [text]
    const words = parts.filter((p) => !p.startsWith('tone:')).join(' ')
    // Never leave the mic closed if a sound fails to finish.
    setTimeout(done, 2500 + words.length * 70)
    const srcs = parts.map(clip)
    if (srcs.every(Boolean)) return play(srcs as string[], done)
    // No recording for this line (new text): fall back to the browser voice, fine on desktop.
    log(`no clip for "${words}"`)
    const synth = window.speechSynthesis
    if (!synth) return
    synth.cancel()
    const u = new SpeechSynthesisUtterance(words)
    u.lang = 'en-US'
    u.onend = done
    u.onerror = done
    synth.speak(u)
  })

// Safari plays web audio as "ambient" by default, which iOS mutes with the silent switch.
// "playback" is the media channel music and video use (Audio Session API, Safari 16.4+).
const setPlaybackSession = () => {
  const session = (navigator as Navigator & { audioSession?: { type: string } }).audioSession
  if (session) session.type = 'playback'
}
setPlaybackSession()

// Tones are generated as small WAV files from a list of [frequency, ms] notes.
const wav = (notes: [number, number][], volume: number) => {
  const rate = 22050
  const lens = notes.map(([, ms]) => Math.floor((rate * ms) / 1000))
  const n = lens.reduce((x, y) => x + y, 0)
  const view = new DataView(new ArrayBuffer(44 + n * 2))
  const str = (o: number, t: string) => [...t].forEach((c, i) => view.setUint8(o + i, c.charCodeAt(0)))
  str(0, 'RIFF'); view.setUint32(4, 36 + n * 2, true); str(8, 'WAVEfmt ')
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true)
  view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true)
  str(36, 'data'); view.setUint32(40, n * 2, true)
  let at = 0
  notes.forEach(([freq], k) => {
    const len = lens[k]
    for (let i = 0; i < len; i++) {
      const fade = Math.min(1, i / 120, (len - i) / (len * 0.6)) // quick attack, soft decay
      view.setInt16(44 + (at + i) * 2, Math.sin((2 * Math.PI * freq * i) / rate) * fade * volume * 32767, true)
    }
    at += len
  })
  return URL.createObjectURL(new Blob([view], { type: 'audio/wav' }))
}

const tones = new Map<number, string>()
const toneUrl = (freq: number) => {
  if (!tones.has(freq)) tones.set(freq, wav([[freq, 250]], 0.5))
  return tones.get(freq)!
}

// Short tone for countdown steps. Skipped if the app is mid-sentence, so it never cuts speech.
export const chime = (freq = 880) => {
  if (stopSpeaking) return
  play([toneUrl(freq)])
}

// Feedback that an input registered: a vibration (Android) or edge pulse, plus a soft tick on its own element,
// so it never cuts off speech. "confirm" (thumbs up, yes, an answer) rises; anything else ticks.
const ackPlayer = new Audio()
const acks = { confirm: '', tick: '' }
export const feedback = (kind: 'confirm' | 'tick') => {
  haptic()
  acks.confirm ||= wav([[1320, 45], [1760, 70]], 0.28)
  acks.tick ||= wav([[1500, 35]], 0.22)
  ackPlayer.src = acks[kind]
  ackPlayer.play().catch(() => {})
}

// Haptics: Android vibrates. iOS gives web pages no haptics without a real touch on the screen
// (inputs here come from the camera, mic or remote), so the frame edge pulses instead.
const haptic = () => {
  if ('vibrate' in navigator) navigator.vibrate(12)
  const f = frame()
  f.classList.remove('is-ack')
  void f.offsetWidth
  f.classList.add('is-ack')
}

// iOS only allows sound when the first sound starts inside a tap (click), so the phone shows a
// one-time "Tap to turn on sound" screen. Playing both elements here unlocks them for good.
export const unlockSound = () => {
  setPlaybackSession()
  feedback('confirm')
  speak(['tone:660', 'Sound on.'])
  log('tap: sound unlocked')
}

// Run fn once a condition has held for ms (near/far switching waits 1 s so it never flickers).
export const afterHold = (ms: number) => {
  let timer = 0
  return (holding: boolean, fn: () => void) => {
    clearTimeout(timer)
    if (holding) timer = window.setTimeout(fn, ms)
  }
}

// A pill is always a gesture to make; the word beside it is what to say instead.
// Tapping a pill is a simulator shortcut for making that gesture; the real app is never touched.
export const gesturePill = (node: IconNode, word: string, g: Gesture) => {
  const el = h('div', 'pill')
  el.append(icon(node, 'pill-icon'), h('span', 'pill-word', word))
  el.addEventListener('click', () => emit({ type: 'gesture', g }))
  return el
}
