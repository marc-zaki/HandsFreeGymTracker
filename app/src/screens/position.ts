import type { Screen } from '../main'
import { exercises, figure } from '../exercises'
import { profile, ZONE } from '../profile'
import { chime, h, micOrb, setFrame, speak } from '../ui'

// FAR layout from here on: read from about 2.5 m, so at most two words on screen; the rest is spoken.
const exercise = () => exercises.find((x) => x.id === profile.exercise) ?? exercises[1]
const inZone = (m: number) => m >= ZONE.min && m <= ZONE.max
const fmt = (m: number) => `${m.toFixed(1)} m`

// Meter from 0.5 m to 3.5 m with the green zone; the marker is where the user stands.
const meter = () => {
  const el = h('div', 'meter')
  const pos = (m: number) => `${((Math.min(3.5, Math.max(0.5, m)) - 0.5) / 3) * 100}%`
  const zone = h('span', 'meter-zone')
  zone.style.left = pos(ZONE.min)
  zone.style.right = `calc(100% - ${pos(ZONE.max)})`
  const you = h('span', 'meter-you')
  el.append(zone, you)
  return { el, set: (m: number) => (you.style.left = pos(m)) }
}

// 03 · Step back: shows how far to move, not just which way.
export const position = (go: (id: string) => void, back: () => void): Screen => {
  const el = h('section', 'screen far position')
  const orb = micOrb()
  const top = h('header', 'topbar')
  top.append(orb.el)
  const say = h('h1', 't-far')
  const amount = h('p', 't-display amount')
  const m = meter()
  el.append(top, say, amount, m.el)

  let lastDir = 0
  const draw = () => {
    const d = profile.distance
    m.set(d)
    if (inZone(d)) {
      setFrame('ready')
      say.textContent = 'Good'
      amount.textContent = ''
      chime(1040)
      setTimeout(() => go('03b'), 500)
      return
    }
    const dir = d < ZONE.min ? 1 : -1
    setFrame('adjust')
    say.textContent = dir > 0 ? 'Step back' : 'Step in'
    amount.textContent = fmt(dir > 0 ? ZONE.min - d + 0.1 : d - ZONE.max + 0.1)
    if (dir !== lastDir) speak(dir > 0 ? 'One step back.' : 'Step in a little.', orb)
    lastDir = dir
  }
  draw()

  return {
    el,
    handle(e) {
      if (e.type === 'distance') {
        profile.distance = e.m
        draw()
      }
      if (e.type === 'voice' && e.cmd === 'back') back()
    },
    leave: () => window.speechSynthesis?.cancel(),
  }
}

// 03b · Ready: starts only when the user is in the zone and holds still; 3, 2, 1.
export const ready = (go: (id: string) => void, back: () => void): Screen => {
  const el = h('section', 'screen far ready')
  const orb = micOrb()
  const top = h('header', 'topbar')
  top.append(orb.el)
  const say = h('h1', 't-far', 'Hold still')
  const stage = h('div', 'ready-stage')
  const fig = figure(exercise().pose, 'figure skeleton')
  const count = h('p', 't-display countdown')
  stage.append(fig, count)
  el.append(top, say, stage)

  let timer = 0
  let n = 0
  setFrame('ready')
  // Coming back from rest or review the user may not be in the zone yet.
  if (!inZone(profile.distance)) setTimeout(() => go('03'))
  else speak('Hold still.', orb)

  const cancel = () => {
    clearInterval(timer)
    timer = 0
    stage.classList.remove('is-counting')
    say.textContent = 'Hold still'
  }

  const countdown = () => {
    if (timer) return
    n = 3
    stage.classList.add('is-counting')
    say.textContent = 'Ready'
    count.textContent = String(n)
    chime(660)
    timer = window.setInterval(() => {
      n--
      if (n > 0) {
        count.textContent = String(n)
        chime(660)
        return
      }
      clearInterval(timer)
      chime(1040)
      go('04')
    }, 1000)
  }

  return {
    el,
    handle(e) {
      if (e.type === 'pose:still') countdown()
      if (e.type === 'distance') {
        profile.distance = e.m
        if (!inZone(e.m)) {
          cancel()
          go('03')
        }
      }
      if (e.type === 'bodyLost') {
        cancel()
        go('03')
      }
      if (e.type === 'voice' && e.cmd === 'back') back()
    },
    leave: () => {
      clearInterval(timer)
      window.speechSynthesis?.cancel()
    },
  }
}
