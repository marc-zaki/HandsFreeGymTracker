import '@fontsource/barlow/500.css'
import '@fontsource/barlow/600.css'
import '@fontsource/barlow-condensed/600.css'
import '@fontsource/barlow-condensed/700.css'
import './styles.css'
import { on, type AppEvent } from './events'
import { initSim, isRemote, phoneLog, reportScreen } from './sim'
import { Volume2 } from 'lucide'
import { bargeIn, feedback, h, icon, setLog, unlockSound } from './ui'
import { startCamera } from './camera'
import { hideCursor, moveCursor } from './cursor'
import { onEmotion, onGaze, onProfile, onScreen } from './adapt'

setLog(phoneLog)
import { login } from './screens/login'
import { setup } from './screens/setup'
import { pick } from './screens/pick'
import { position, ready } from './screens/position'
import { live } from './screens/live'
import { rest } from './screens/rest'
import { review, end } from './screens/review'

export type Screen = { el: HTMLElement; handle(e: AppEvent): void; leave?(): void }
type Factory = (go: (id: string) => void, back: () => void) => Screen

const screens: Record<string, Factory> = {
  '00': login,
  '01': setup,
  '02': pick,
  '03': position,
  '03b': ready,
  '04': live,
  '05': rest,
  '06': review,
  end,
}

const names: Record<string, string> = {
  '00': '00 · Login',
  '01': '01 · Voice setup',
  '02': '02 · Pick exercise',
  '03': '03 · Step back',
  '03b': '03b · Ready',
  '04': '04 · Live set',
  '05': '05 · Rest',
  '06': '06 · Set review',
  end: 'Workout saved',
}

const frame = document.getElementById('frame')!
let current: Screen | null = null

const history: string[] = []

const show = (id: string) => {
  hideCursor()
  current?.leave?.()
  current = screens[id](go, back)
  onScreen(id, current.el) // Phase IV: save this screen's gaze heatmap, apply the stored one
  frame.replaceChildren(current.el)
  reportScreen(id)
}

const go = (id: string) => {
  history.push(id)
  show(id)
}

// Open palm or "back" on a screen, or Esc in the simulator: previous screen.
const back = () => {
  if (history.length < 2) return
  history.pop()
  show(history[history.length - 1])
}
window.addEventListener('keydown', (e) => e.key === 'Escape' && back())

initSim(names)
if (!isRemote) {
  const gate = h('button', 'soundgate')
  gate.type = 'button'
  gate.append(icon(Volume2, 'soundgate-icon'), h('span', 't-title', 'Tap to start'))
  gate.addEventListener('click', () => {
    unlockSound()
    startCamera()
    gate.remove()
  })
  // Phones need the explicit tap (sound + camera); on a laptop any first click unlocks sound,
  // and ?camera streams the laptop webcam instead, for testing the engine without the phone.
  if (new URLSearchParams(location.search).has('camera')) startCamera()
  if (matchMedia('(pointer: coarse)').matches) document.body.append(gate)
  else
    window.addEventListener(
      'click',
      () => {
        unlockSound()
      },
      { once: true },
    )
  on((e) => {
    // The hand cursor arrives ~12 times a second: draw it, let the screen point with it, skip the rest.
    if (e.type === 'hand') {
      moveCursor(e)
      current?.handle(e)
      return
    }
    // Phase IV signals that adapt every screen (adapt.ts); gaze arrives ~6 times a second.
    if (e.type === 'gaze') return onGaze(e)
    if (e.type === 'object' || e.type === 'action') return // used by the AR app and the study
    if (e.type === 'emotion') onEmotion(e.label)
    if (e.type === 'profile:loaded') onProfile(e)
    if (e.type === 'voice' || e.type === 'voice:answer') bargeIn()
    // An input "registered" if the screen visibly reacted; ignored inputs (a gesture mid-set)
    // stay silent, which is feedback too.
    const before = frame.innerHTML + frame.dataset.state
    current?.handle(e)
    if (e.type !== 'gesture' && e.type !== 'voice' && e.type !== 'voice:answer') return
    if (frame.innerHTML + frame.dataset.state === before) return
    const yes =
      (e.type === 'gesture' && (e.g === 'thumbsUp' || e.g === 'point')) ||
      (e.type === 'voice' && (e.cmd === 'yes' || e.cmd === 'nextSet')) ||
      (e.type === 'voice:answer' && e.confidence >= 0.6)
    feedback(yes ? 'confirm' : 'tick')
  })
  go(new URLSearchParams(location.search).get('screen') ?? '00')
}

if (import.meta.env.PROD && 'serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js')
