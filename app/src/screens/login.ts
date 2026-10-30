import { Bluetooth, Smartphone, ThumbsDown, ThumbsUp } from 'lucide'
import type { AppEvent } from '../events'
import type { Screen } from '../main'
import { profile } from '../profile'
import { gesturePill, h, icon, micOrb, setFrame, speak } from '../ui'

// 00 · Login. The engine recognises a registered phone over Bluetooth; the user confirms hands-free.
export const login = (go: (id: string) => void): Screen => {
  const el = h('section', 'screen near login')
  const orb = micOrb()
  const top = h('header', 'topbar')
  top.append(orb.el)
  const body = h('div', 'login-body')
  el.append(top, body)

  let found: Extract<AppEvent, { type: 'login:found' }> | null = null
  let locked = false

  const searching = () => {
    found = null
    locked = false
    setFrame('listening')
    orb.set('idle')
    const radar = h('div', 'radar')
    radar.append(h('span', 'radar-ring'), h('span', 'radar-ring'), icon(Smartphone, 'radar-phone'))
    const badge = h('div', 'bt-badge')
    badge.append(icon(Bluetooth, 'icon'))
    radar.append(badge)
    body.replaceChildren(
      radar,
      h('h1', 't-title', 'Looking for your phone'),
      h('p', 't-body muted', 'Keep it in your pocket'),
    )
  }

  const ask = (f: NonNullable<typeof found>) => {
    found = f
    setFrame('listening')
    const name = h('p', 't-value name', f.name)
    name.style.setProperty('--chars', String(f.name.length))
    const device = h('p', 't-body muted device')
    device.append(icon(Smartphone, 'icon-inline'), document.createTextNode(f.device))
    const pills = h('div', 'pills')
    pills.append(gesturePill(ThumbsUp, 'Yes', 'thumbsUp'), gesturePill(ThumbsDown, 'No', 'thumbsDown'))
    body.replaceChildren(h('h1', 't-title', 'Is this you?'), name, device, pills)
    speak([`Is this you, ${f.name}?`, 'Say yes, or give a thumbs up.'], orb)
  }

  const answer = (yes: boolean) => {
    if (!found || locked) return
    locked = true
    const pill = body.querySelectorAll('.pill')[yes ? 0 : 1]
    pill?.classList.add(yes ? 'is-confirmed' : 'is-rejected')
    if (yes) {
      setFrame('ready')
      profile.name = found.name
      profile.device = found.device
      speak(`Welcome back, ${found.name}.`, orb).then(() => go('01'))
    } else {
      setTimeout(searching, 600)
    }
  }

  searching()

  return {
    el,
    handle(e) {
      if (e.type === 'login:found' && !found) return ask(e)
      // Mic is closed while the app speaks, so it never answers its own question.
      if (e.type === 'voice' && orb.state === 'listening') {
        if (e.cmd === 'yes') answer(true)
        if (e.cmd === 'no' || e.cmd === 'back') answer(false)
      }
      if (e.type === 'gesture') {
        if (e.g === 'thumbsUp') answer(true)
        if (e.g === 'thumbsDown' || e.g === 'palm') answer(false)
      }
    },
    leave: () => window.speechSynthesis?.cancel(),
  }
}
