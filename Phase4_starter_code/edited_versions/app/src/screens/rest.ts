import { ChevronsUp } from 'lucide'
import type { Screen } from '../main'
import { formScore, NEAR_AT, profile, REST_S } from '../profile'
import { afterHold, chime, h, icon, micOrb, setFrame, speak } from '../ui'

// 05 · Rest. Two things readable from the rack: time left and one form score.
// Walking closer is how the user navigates into detail (06).
export const rest = (go: (id: string) => void): Screen => {
  const set = profile.sets[profile.sets.length - 1]
  const el = h('section', 'screen far rest')
  const orb = micOrb()
  const closer = h('div', 'closer')
  closer.append(icon(ChevronsUp, 'closer-icon'))
  closer.setAttribute('aria-label', 'Walk closer for details')
  const top = h('header', 'topbar')
  top.append(closer, orb.el)

  const R = 104
  const C = 2 * Math.PI * R
  const ring = h('div', 'timer')
  ring.innerHTML = `<svg viewBox="0 0 240 240" aria-hidden="true"><circle cx="120" cy="120" r="${R}" class="timer-track"/><circle cx="120" cy="120" r="${R}" class="timer-fill" style="stroke-dasharray:${C}"/></svg>`
  const secs = h('p', 't-display timer-secs')
  ring.append(secs)
  const fill = ring.querySelector<SVGCircleElement>('.timer-fill')!
  const score = h('p', 't-far score', `${formScore(set?.reps ?? [])}%`)
  const label = h('p', 't-far muted score-label', 'form')
  el.append(top, ring, score, label)

  const near = afterHold(1000)
  let left = 0
  const tick = () => {
    left = Math.max(0, Math.ceil((profile.restEndsAt - Date.now()) / 1000))
    secs.textContent = String(left)
    fill.style.strokeDashoffset = String(C * (1 - Math.min(1, left / (profile.restTotal || REST_S))))
    if (left === 0) end()
  }
  const end = () => {
    clearInterval(timer)
    profile.restTotal = 0 // the longer rest was for this set only
    chime(1040)
    go('03b')
  }

  setFrame('listening')
  const timer = window.setInterval(tick, 250)
  tick()
  if (profile.restEndsAt - Date.now() > ((profile.restTotal || REST_S) - 2) * 1000) speak(['Rest.', String(formScore(set?.reps ?? [])), 'percent form.'], orb)

  return {
    el,
    handle(e) {
      if (e.type === 'distance') {
        profile.distance = e.m
        near(e.m < NEAR_AT, () => go('06'))
      }
      if (e.type === 'voice' && orb.state === 'listening' && (e.cmd === 'skip' || e.cmd === 'nextSet')) end()
    },
    leave: () => {
      clearInterval(timer)
      near(false, () => {})
      window.speechSynthesis?.cancel()
    },
  }
}
