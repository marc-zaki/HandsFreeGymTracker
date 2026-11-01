import { ArrowLeftRight, ChevronLeft, ChevronRight, ScanFace, ThumbsUp } from 'lucide'
import type { Screen } from '../main'
import { cursorOver, pointer } from '../cursor'
import { exercises, figure } from '../exercises'
import { profile } from '../profile'
import { gesturePill, h, icon, micOrb, setFrame, speak } from '../ui'

// 02 · Pick exercise. Browse the cards by pointing at the ◀ ▶ arrows (hold the hand cursor on one);
// start with a thumbs up, by saying the exercise name, or by pointing at the card for 2 s.
const ARM_MS = 300
const DWELL_MS = 2000

export const pick = (go: (id: string) => void, back: () => void): Screen => {
  const el = h('section', 'screen near pick')
  const orb = micOrb()
  const top = h('header', 'topbar')
  top.append(h('h1', 't-title', 'Pick one'), orb.el)

  let index = Math.max(0, exercises.findIndex((x) => x.id === profile.exercise))
  let done = false
  let dwell = 0

  const track = h('div', 'track')
  const cards = exercises.map((x) => {
    const card = h('article', 'xcard')
    const ring = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
    ring.setAttribute('viewBox', '0 0 48 48')
    ring.setAttribute('class', 'dwell')
    ring.innerHTML = '<circle cx="24" cy="24" r="20" class="dwell-track"/><circle cx="24" cy="24" r="20" class="dwell-fill"/>'
    const face = h('p', 't-body face')
    face.title = `Face the camera: ${x.face}`
    face.append(icon(x.face === 'Front' ? ScanFace : ArrowLeftRight, 'icon-inline'), document.createTextNode(x.face))
    card.append(ring, figure(x.pose), h('h2', 't-title xname', x.name), face)
    track.append(card)
    return card
  })
  const carousel = h('div', 'carousel')
  carousel.append(track)

  const dots = h('div', 'dots')
  const prev = h('div', 'target')
  prev.append(icon(ChevronLeft, 'target-icon'))
  prev.setAttribute('aria-label', 'Previous exercise')
  const next = h('div', 'target')
  next.append(icon(ChevronRight, 'target-icon'))
  next.setAttribute('aria-label', 'Next exercise')
  const nav = h('div', 'navrow')
  nav.append(prev, dots, next)
  const pill = gesturePill(ThumbsUp, '', 'thumbsUp')
  const pills = h('div', 'pills')
  pills.append(pill)
  el.append(top, carousel, nav, pills)

  const draw = () => {
    const x = exercises[index]
    el.style.setProperty('--i', String(index))
    cards.forEach((c, n) => c.classList.toggle('is-focused', n === index))
    dots.replaceChildren(...exercises.map((_, n) => h('span', n === index ? 'dot is-current' : 'dot')))
    dots.setAttribute('aria-label', `${index + 1} of ${exercises.length}`)
    pill.querySelector('.pill-word')!.textContent = `Start ${x.short}`
  }

  const cancelDwell = () => {
    clearTimeout(dwell)
    cards[index].classList.remove('is-dwelling')
  }

  const move = (d: 1 | -1) => {
    if (done) return
    cancelDwell()
    index = Math.min(exercises.length - 1, Math.max(0, index + d))
    draw()
  }

  const start = () => {
    if (done) return
    done = true
    cancelDwell()
    const x = exercises[index]
    profile.exercise = x.id
    setFrame('ready')
    cards[index].classList.add('is-selected')
    pill.classList.add('is-confirmed')
    speak([`${x.name}.`, `Face the phone ${x.face === 'Front' ? 'straight on' : 'side on'}.`], orb).then(() => go('03'))
  }

  // Point at the arrows: holding the cursor on one steps through the cards (slower than the number
  // picker, one card at a time).
  const point = pointer(() => ({ prev, next }), (id) => move(id === 'next' ? 1 : -1), { dwell: 600, repeat: 700 })

  // Point and hold: arms after 300 ms of stillness, fills over 2 s. Only on the focused card: a
  // pointing hand aimed at an arrow must never start the exercise.
  const pointAndHold = () => {
    if (done || !cursorOver(cards[index], 0) || cards[index].classList.contains('is-dwelling')) return
    cards[index].classList.add('is-dwelling')
    dwell = window.setTimeout(start, ARM_MS + DWELL_MS)
  }

  setFrame('listening')
  draw()
  speak('Point at the arrows to browse. Thumbs up to start.', orb)

  return {
    el,
    handle(e) {
      if (e.type === 'hand') {
        point.update()
        // Moving off the card cancels a point-and-hold in progress.
        if (cards[index].classList.contains('is-dwelling') && !cursorOver(cards[index], 24)) cancelDwell()
        return
      }
      if (e.type === 'gesture') {
        // swipeL/R now only come from the Mac remote's arrow keys
        if (e.g === 'swipeL') move(1)
        if (e.g === 'swipeR') move(-1)
        if (e.g === 'thumbsUp') start()
        if (e.g === 'point') pointAndHold()
        if (e.g === 'palm') back()
      }
      if (orb.state !== 'listening') return
      if (e.type === 'voice' && e.cmd === 'yes') start()
      if (e.type === 'voice' && e.cmd === 'back') back()
      if (e.type === 'voice:answer' && e.confidence >= 0.6) {
        // Saying a name jumps to that card and starts it.
        const said = e.text.toLowerCase()
        const hit = exercises.findIndex((x) => said.includes(x.name.toLowerCase().split(' ')[0]) || said.includes(x.id))
        if (e.text !== 'demo' && hit < 0) return
        if (hit >= 0) index = hit
        draw()
        start()
      }
    },
    leave: () => {
      clearTimeout(dwell)
      window.speechSynthesis?.cancel()
    },
  }
}
