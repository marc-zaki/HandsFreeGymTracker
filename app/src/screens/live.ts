import { ArrowDownToLine, Dumbbell, MoveHorizontal, Pause, Shuffle } from 'lucide'
import type { Screen } from '../main'
import { exercises } from '../exercises'
import { faultInfo, formScore, profile, REST_S, ZONE, type RepMark } from '../profile'
import { sendProfile } from '../sim'
import { h, icon, micOrb, setFrame, speak } from '../ui'

// 04 · Live set. The rep count is the largest thing on screen; everything else can be missed.
// Hands hold the weight, so gestures are ignored: only "pause", "skip" and "done" are heard.
const SHOW_CORRECTION_MS = 1500

export const live = (go: (id: string) => void): Screen => {
  const x = exercises.find((e) => e.id === profile.exercise) ?? exercises[1]
  const el = h('section', 'screen far live')
  const orb = micOrb()
  const band = h('div', 'band')
  const top = h('header', 'topbar')
  top.append(orb.el)
  const count = h('p', 't-hero count', '0')
  count.setAttribute('aria-live', 'polite')
  band.setAttribute('role', 'alert')
  const dots = h('div', 'repdots')
  const paused = h('div', 'paused')
  paused.append(icon(Pause, 'paused-icon'), h('p', 't-far', 'Paused'))
  el.append(top, band, count, dots, paused)

  const marks: RepMark[] = []
  const faults: (string | null)[] = []
  const moves: (string | null)[] = [] // what DollarPy recognised each rep as
  const times: number[] = []
  let pending: string | null = null
  let shownAt = 0
  let isPaused = false
  let finished = false

  const drawDots = () =>
    dots.replaceChildren(
      ...Array.from({ length: x.reps }, (_, n) => h('span', `rd ${marks[n] ? `is-${marks[n]}` : n === marks.length ? 'is-next' : ''}`)),
    )

  const calm = () => {
    band.className = 'band'
    band.replaceChildren()
    setFrame('listening')
  }

  // One correction per rep, shown and spoken at once, on screen at least 1.5 s.
  const correct = (kind: string) => {
    const info = faultInfo[kind]
    if (!info || pending) return
    pending = kind
    shownAt = Date.now()
    band.className = `band is-${info.mark}`
    band.replaceChildren(icon(kind === 'depth' ? ArrowDownToLine : MoveHorizontal, 'band-icon'), h('span', 'band-text', info.label))
    setFrame(info.mark === 'fault' ? 'fault' : 'adjust')
    // When frustrated (profile.calm), corrections stay on screen and the app speaks less.
    if (!profile.calm) speak(info.say, orb)
  }

  // DollarPy saw reps of another exercise: say so instead of silently not counting them.
  const wrongMove = (seen: string) => {
    const other = exercises.find((ex) => ex.id === seen)
    if (!other || pending) return
    shownAt = Date.now()
    band.className = 'band is-warn'
    band.replaceChildren(icon(Shuffle, 'band-icon'), h('span', 'band-text', 'Wrong move'))
    setFrame('adjust')
    speak(`That looks like a ${other.short}.`, orb)
    setTimeout(() => !pending && calm(), SHOW_CORRECTION_MS + 500)
  }

  // A rep was not counted because no bottle is in view (pose.py): ask for it, at most every 4 s.
  let hintAt = 0
  const holdHint = () => {
    if (pending || Date.now() - hintAt < 4000) return
    hintAt = shownAt = Date.now()
    band.className = 'band is-warn'
    band.replaceChildren(icon(Dumbbell, 'band-icon'), h('span', 'band-text', 'Hold the bottle'))
    setFrame('adjust')
    speak('Hold the bottle.', orb)
    setTimeout(() => !pending && calm(), SHOW_CORRECTION_MS + 500)
  }

  const rep = (move: string | null = null) => {
    moves.push(move)
    const kind = pending
    marks.push(kind ? faultInfo[kind].mark : 'ok')
    faults.push(kind)
    times.push(Date.now())
    pending = null
    count.textContent = String(marks.length)
    count.classList.remove('is-bump')
    void count.offsetWidth
    count.classList.add('is-bump')
    drawDots()
    if (!kind) {
      const wait = Math.max(0, SHOW_CORRECTION_MS - (Date.now() - shownAt))
      setTimeout(() => !pending && calm(), wait)
    }
    // A chime and the spoken count mark each rep.
    speak(['tone:880', String(marks.length)], orb)
    if (marks.length >= x.reps) finish()
  }

  const pause = (on: boolean) => {
    if (finished || isPaused === on) return
    isPaused = on
    el.classList.toggle('is-paused', on)
    if (on) {
      setFrame('adjust')
      speak('Paused. Step back in to continue.', orb)
    } else {
      calm()
      speak('Go.', orb)
    }
  }

  const finish = () => {
    if (finished) return
    finished = true
    const tempo = times.length > 1 ? (times[times.length - 1] - times[0]) / 1000 / (times.length - 1) : 0
    profile.sets.push({ exercise: x.id, reps: marks, faults, tempo, moves })
    sendProfile({ op: 'update', set: { exercise: x.id, reps: marks, faults, formScore: formScore(marks), tempo, moves } })
    const restS = profile.restTotal || REST_S
    profile.restTotal = restS
    profile.restEndsAt = Date.now() + restS * 1000
    setFrame('ready')
    speak('Set done. Rest.', orb)
    setTimeout(() => go('05'), 900)
  }

  calm()
  drawDots()
  speak('Go.', orb)

  return {
    el,
    handle(e) {
      if (finished) return
      if (e.type === 'bodyLost') return pause(true)
      // The mic is closed while the app talks, so it never hears itself.
      if (e.type === 'voice' && orb.state !== 'listening') return
      if (isPaused) {
        if (e.type === 'pose:still' || (e.type === 'voice' && e.cmd === 'pause')) pause(false)
        if (e.type === 'distance' && e.m >= ZONE.min && e.m <= ZONE.max) pause(false)
        return
      }
      if (e.type === 'rep') rep(e.move ?? null)
      if (e.type === 'move') wrongMove(e.exercise)
      if (e.type === 'noObject') holdHint()
      if (e.type === 'fault') correct(e.kind)
      if (e.type === 'voice') {
        if (e.cmd === 'pause') pause(true)
        if (e.cmd === 'done' || e.cmd === 'skip') finish()
      }
      // e.type === 'gesture' is ignored on purpose: gripping the bar must not trigger anything.
    },
    leave: () => window.speechSynthesis?.cancel(),
  }
}
