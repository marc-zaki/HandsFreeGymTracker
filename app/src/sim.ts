import { emit, type AppEvent } from './events'
import { profile } from './profile'

// Phase 2 has no sensors: keys and the panel stand in for the camera, mic and Bluetooth.
// Open the app with ?remote on the Mac and every press is relayed to the phone through the
// Vite dev server (see vite.config.ts), as if the user had spoken or gestured at the phone.
const marc: AppEvent = {
  type: 'login:found',
  name: 'Marc',
  device: "Marc's iPhone",
  mac: 'A4:83:E7:2C:19:5B',
  // A second phone in range, to demo choosing between nearby people.
  nearby: [
    { name: 'Marc', device: "Marc's iPhone", mac: 'A4:83:E7:2C:19:5B', rssi: -42 },
    { name: 'Andrawes', device: "Andrawes's iPhone", mac: 'F2:10:9C:44:0B:7E', rssi: -58 },
  ],
}

const keys: [string, string, string, AppEvent][] = [
  ['Bluetooth', 'g', 'Phone found', marc],
  ['Voice', 'a', 'Answer, clear (94%)', { type: 'voice:answer', text: 'demo', confidence: 0.94 }],
  ['Voice', 'm', 'Answer, unsure (72%)', { type: 'voice:answer', text: 'demo', confidence: 0.72 }],
  ['Voice', 'q', 'Answer lost in noise', { type: 'voice:answer', text: 'demo', confidence: 0.4 }],
  ['Voice', 'k', '"Squat"', { type: 'voice:answer', text: 'squat', confidence: 0.95 }],
  ['Voice', 'c', '"Curl"', { type: 'voice:answer', text: 'curl', confidence: 0.95 }],
  ['Voice', 'v', '"Press"', { type: 'voice:answer', text: 'press', confidence: 0.95 }],
  ['Voice', 'i', '"Push-up"', { type: 'voice:answer', text: 'push-up', confidence: 0.95 }],
  ['Voice', 'y', '"Yes"', { type: 'voice', cmd: 'yes' }],
  ['Voice', 'n', '"No"', { type: 'voice', cmd: 'no' }],
  ['Voice', 'b', '"Back"', { type: 'voice', cmd: 'back' }],
  ['Voice', 'p', '"Pause"', { type: 'voice', cmd: 'pause' }],
  ['Voice', 's', '"Skip"', { type: 'voice', cmd: 'skip' }],
  ['Voice', 'd', '"Done"', { type: 'voice', cmd: 'done' }],
  ['Voice', 'x', '"Next set"', { type: 'voice', cmd: 'nextSet' }],
  ['Gesture', 'u', 'Thumbs up', { type: 'gesture', g: 'thumbsUp' }],
  ['Gesture', 'j', 'Thumbs down', { type: 'gesture', g: 'thumbsDown' }],
  ['Gesture', 'o', 'Open palm', { type: 'gesture', g: 'palm' }],
  ['Gesture', 'ArrowLeft', 'Swipe left', { type: 'gesture', g: 'swipeL' }],
  ['Gesture', 'ArrowRight', 'Swipe right', { type: 'gesture', g: 'swipeR' }],
  ['Gesture', 'ArrowUp', 'Swipe up', { type: 'gesture', g: 'swipeU' }],
  ['Gesture', 'ArrowDown', 'Swipe down', { type: 'gesture', g: 'swipeD' }],
  ['Gesture', 'h', 'Point and hold', { type: 'gesture', g: 'point' }],
  ['Body', '1', 'Stand at 1.0 m', { type: 'distance', m: 1 }],
  ['Body', '2', 'Stand at 2.0 m', { type: 'distance', m: 2 }],
  ['Body', '3', 'Stand at 2.5 m', { type: 'distance', m: 2.5 }],
  ['Body', '4', 'Stand at 3.2 m', { type: 'distance', m: 3.2 }],
  ['Body', ' ', 'Hold still', { type: 'pose:still' }],
  ['Body', 'r', 'Count a rep', { type: 'rep' }],
  ['Body', 'f', 'Fault: knees in', { type: 'fault', kind: 'kneesOut' }],
  ['Body', 'w', 'Warning: too shallow', { type: 'fault', kind: 'depth' }],
  ['Body', 'l', 'Leave the frame', { type: 'bodyLost' }],
  ['Phase IV', 'z', 'Face: Marc', { type: 'face:id', name: 'Marc', confidence: 0.78 }],
  ['Phase IV', '0', 'Face: unknown', { type: 'face:id', name: 'unknown', confidence: 0.35 }],
  ['Phase IV', 'e', 'Emotion: happy', { type: 'emotion', label: 'happy', score: 0.9 }],
  ['Phase IV', 't', 'Emotion: sad', { type: 'emotion', label: 'sad', score: 0.8 }],
  ['Phase IV', '5', 'Emotion: angry', { type: 'emotion', label: 'angry', score: 0.8 }],
  ['Phase IV', '7', 'Gaze heatmap on/off', { type: 'heatmap' }],
  ['Phase IV', '8', 'Gaze: top middle', { type: 'gaze', x: 0.5, y: 0.1, cell: 1 }],
]

const keyLabel = (k: string) => ({ ' ': 'Space', ArrowLeft: '←', ArrowRight: '→', ArrowUp: '↑', ArrowDown: '↓' })[k] ?? k.toUpperCase()

const params = new URLSearchParams(location.search)
export const isRemote = params.has('remote')
const relay = import.meta.hot

const back = () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
const fire = (ev: AppEvent) => (isRemote ? relay?.send('sim:event', ev) : emit(ev))
const fireBack = () => (isRemote ? relay?.send('sim:back') : back())

// Phone → dev server log, so problems on the real device can be read on the Mac.
export const phoneLog = (msg: string) => relay?.send('sim:log', msg)

// Profile CRUD: the phone asks engine/profiles.py to create/read, update or delete the user's profile.
export type ProfileMsg =
  | { op: 'login'; name: string }
  | { op: 'update'; set?: object; height?: number; weight?: number; screen?: string; exercise?: string; heatmap?: object; mood?: string }
  | { op: 'delete' }
export const sendProfile = (msg: ProfileMsg) => {
  if (!isRemote) relay?.send('sim:profile', msg)
}

// The phone tells the engine when it is speaking, so engine/voice.py ignores the mic meanwhile.
export const reportMute = (on: boolean) => relay?.send('sim:mute', { on })

// The phone tells the remote which screen it is on.
let screenId = ''
export const reportScreen = (id: string) => {
  if (id !== screenId) phoneLog(`screen ${id}`)
  screenId = id
  // The engine needs the screen and exercise too: it counts reps only on 04, for the chosen exercise.
  relay?.send('sim:screen', { id, exercise: profile.exercise })
}

export const initSim = (screenNames: Record<string, string>) => {
  window.addEventListener('keydown', (e) => {
    if (!e.isTrusted || e.metaKey || e.ctrlKey || e.altKey || (e.target as HTMLElement).closest('input')) return
    if (e.key === '`') return document.body.classList.toggle('dev')
    if (e.key === 'Escape' && isRemote) return fireBack()
    const hit = keys.find(([, k]) => k === e.key)
    if (!hit) return
    e.preventDefault()
    flash(hit[1])
    fire(hit[3])
  })

  const panel = document.createElement('aside')
  panel.className = 'devpanel'
  panel.setAttribute('aria-label', 'Simulator')
  const title = document.createElement('h2')
  title.textContent = isRemote ? 'Remote' : 'Simulator'
  const status = document.createElement('p')
  status.className = 'devstatus'
  panel.append(title)
  if (isRemote) panel.append(status)

  const button = (key: string, label: string, onPress: () => void) => {
    const b = document.createElement('button')
    b.type = 'button'
    b.dataset.key = key
    b.innerHTML = `<kbd>${keyLabel(key)}</kbd><span>${label}</span>`
    b.addEventListener('click', onPress)
    return b
  }

  const nav = document.createElement('div')
  nav.className = 'devkeys'
  nav.append(button('Escape', 'Previous screen', fireBack))
  panel.append(nav)

  for (const group of [...new Set(keys.map(([g]) => g))]) {
    const heading = document.createElement('h3')
    heading.textContent = group
    const list = document.createElement('div')
    list.className = 'devkeys'
    for (const [g, k, label, ev] of keys) if (g === group) list.append(button(k, label, () => fire(ev)))
    panel.append(heading, list)
  }
  document.body.append(panel)

  const flash = (key: string) => {
    const b = panel.querySelector<HTMLElement>(`[data-key="${CSS.escape(key)}"]`)
    b?.classList.remove('is-pressed')
    void b?.offsetWidth
    b?.classList.add('is-pressed')
  }

  if (isRemote) {
    document.body.classList.add('remote', 'dev')
    status.textContent = relay ? 'Waiting for the phone…' : 'Run the dev server (npm run dev) to use the remote.'
    // Heartbeat: ask every 2 s; if the phone has not answered for 5 s, say so.
    let lastSeen = 0
    let lastScreen = ''
    const showStatus = () => {
      const live = Date.now() - lastSeen < 5000
      status.classList.toggle('is-live', live)
      status.textContent = live
        ? `Phone connected · ${screenNames[lastScreen] ?? lastScreen}`
        : 'Phone not connected. Open the app on the phone (same Wi-Fi), or pull down to reload it.'
    }
    relay?.on('sim:screen', ({ id }: { id: string }) => {
      lastSeen = Date.now()
      lastScreen = id
      showStatus()
    })
    relay?.send('sim:hello')
    setInterval(() => {
      relay?.send('sim:hello')
      showStatus()
    }, 2000)
    return
  }

  relay?.on('sim:event', (ev: AppEvent) => {
    if (ev.type !== 'hand') phoneLog(`got ${JSON.stringify(ev)}`) // the cursor would flood the log
    emit(ev)
  })
  window.addEventListener('error', (e) => phoneLog(`ERROR ${e.message} @ ${e.filename}:${e.lineno}`))
  window.addEventListener('unhandledrejection', (e) => phoneLog(`REJECTION ${String(e.reason)}`))
  phoneLog(`loaded ${navigator.userAgent}`)
  relay?.on('sim:back', back)
  // The remote says hello every 2 s. Until one arrives the phone shows it is not linked, so a
  // blocked connection (usually an untrusted certificate on iOS) is visible on the phone itself.
  let heard = 0
  relay?.on('sim:hello', () => {
    heard = Date.now()
    document.body.classList.remove('is-offline')
    if (screenId) reportScreen(screenId)
  })
  const offline = document.createElement('p')
  offline.className = 'offline'
  offline.textContent = 'Not linked to the Mac'
  document.body.append(offline)
  document.body.classList.add('is-offline')
  setInterval(() => document.body.classList.toggle('is-offline', Date.now() - heard > 5000), 1000)

  if (params.has('dev') || matchMedia('(min-width: 900px)').matches) document.body.classList.add('dev')

  // ?keys=g,u replays key presses on load, 400 ms apart: handy for screenshots and demos.
  params.get('keys')?.split(',').forEach((k, i) =>
    setTimeout(() => {
      const hit = keys.find(([, key]) => key === k)
      if (hit) emit(hit[3])
    }, 400 * (i + 1)),
  )
}
