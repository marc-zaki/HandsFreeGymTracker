import { Bluetooth, ChevronLeft, ChevronRight, ScanFace, Smartphone, ThumbsDown, ThumbsUp } from 'lucide'
import type { Screen } from '../main'
import { pointer } from '../cursor'
import { profile } from '../profile'
import { addRecorded, gesturePill, h, icon, micOrb, setFrame, speak } from '../ui'
import { sendProfile } from '../sim'

// 00 · Login. The engine finds phones over Bluetooth and offers the closest; with several in range
// the user points at the ◀ ▶ arrows to reach the right person. Confirmed hands-free.
// Phase IV: identity from BOTH Bluetooth and the face (engine/face.py). When the face matches the
// phone's owner the user is logged in with no gesture at all; when it does not, a thumbs up is
// needed. With no phone in range, a known face alone is offered (and needs a thumbs up).
export const login = (go: (id: string) => void): Screen => {
  const el = h('section', 'screen near login')
  const orb = micOrb()
  const top = h('header', 'topbar')
  top.append(orb.el)
  const body = h('div', 'login-body')
  el.append(top, body)

  type Person = { name: string; device: string; mac: string }
  let people: Person[] = []
  let index = 0
  let found: Person | null = null
  let locked = false
  // A phone the user said "No" to is not offered again for a while (the engine re-sends every 5 s).
  const REJECT_MS = 30_000
  const rejected = new Map<string, number>()
  let nav: Record<string, HTMLElement> = {}
  let face = { name: '', at: 0, conf: 0, streak: 0 } // the latest face the camera recognised
  let faceBadge: HTMLElement | null = null
  const FACE_FRESH_MS = 3000
  const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase()

  // Show what the face check says about the person on screen; log in if face and phone agree.
  const checkFace = () => {
    if (!found || !faceBadge || locked) return
    const fresh = Date.now() - face.at < FACE_FRESH_MS
    if (!fresh) {
      faceBadge.className = 'facecheck'
      faceBadge.replaceChildren(icon(ScanFace, 'icon-inline'), document.createTextNode('Look at the phone'))
      return
    }
    const match = same(face.name, found.name)
    faceBadge.className = match ? 'facecheck is-match' : 'facecheck is-mismatch'
    const text = match ? 'Face matches' : face.name === 'unknown' ? 'Face not recognised' : `Face looks like ${face.name}`
    faceBadge.replaceChildren(icon(ScanFace, 'icon-inline'), document.createTextNode(text))
    if (match && found.mac !== 'face') answer(true) // phone + face agree: hands-free login
  }
  const point = pointer(() => nav, (id) => browse(id === 'next' ? 1 : -1), { dwell: 600, repeat: 900 })

  const searching = () => {
    found = null
    people = []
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

  const ask = (f: Person) => {
    found = f
    setFrame('listening')
    const name = h('p', 't-value name', f.name)
    name.style.setProperty('--chars', String(f.name.length))
    const device = h('p', 't-body muted device')
    device.append(icon(Smartphone, 'icon-inline'), document.createTextNode(f.device))
    const pills = h('div', 'pills')
    pills.append(gesturePill(ThumbsUp, 'Yes', 'thumbsUp'), gesturePill(ThumbsDown, 'No', 'thumbsDown'))
    faceBadge = h('p', 'facecheck')
    const parts: HTMLElement[] = [h('h1', 't-title', 'Is this you?'), name, device, faceBadge]
    // Several phones in range: closest first, point at the arrows for the others.
    nav = {}
    if (people.length > 1) {
      const dots = h('div', 'dots')
      dots.append(...people.map((_, n) => h('span', n === index ? 'dot is-current' : 'dot')))
      dots.setAttribute('aria-label', `${index + 1} of ${people.length} nearby`)
      const prev = h('div', 'target')
      prev.append(icon(ChevronLeft, 'target-icon'))
      prev.setAttribute('aria-label', 'Previous person')
      const next = h('div', 'target')
      next.append(icon(ChevronRight, 'target-icon'))
      next.setAttribute('aria-label', 'Next person')
      const row = h('div', 'navrow login-nav')
      row.append(prev, dots, next)
      nav = { prev, next }
      parts.push(row)
    }
    body.replaceChildren(...parts, pills)
    speak([`Is this you, ${f.name}?`, ...(index === 0 ? ['Say yes, or give a thumbs up.'] : [])], orb)
    checkFace()
  }

  const browse = (d: 1 | -1) => {
    if (locked || people.length < 2) return
    index = (index + d + people.length) % people.length
    ask(people[index])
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
      // Phase IV, CRUD Read/Create: the engine loads (or creates) this person's profile and answers
      // with profile:loaded, which says whether setup can be skipped.
      sendProfile({ op: 'login', name: found.name })
      speak(`Welcome back, ${found.name}.`, orb).then(() => go(profile.returning && profile.height && profile.weight ? '02' : '01'))
      return
    }
    rejected.set(found.mac, Date.now())
    if (index < people.length - 1) {
      // "No" moves on to the next person in range before giving up.
      setTimeout(() => {
        locked = false
        index++
        ask(people[index])
      }, 400)
    } else {
      setTimeout(searching, 600)
    }
  }

  searching()

  return {
    el,
    handle(e) {
      if (e.type === 'hand') return point.update()
      if (e.type === 'face:id') {
        face = { name: e.name, at: Date.now(), conf: e.confidence, streak: same(e.name, face.name) ? face.streak + 1 : 1 }
        // No phone in range: a known face seen 3 times in a row is offered on its own.
        if (!found && e.name !== 'unknown' && face.streak >= 3) {
          people = [{ name: e.name, device: 'Recognised by face', mac: 'face' }]
          index = 0
          return ask(people[0])
        }
        return checkFace()
      }
      if (e.type === 'login:found' && !found) {
        people = (e.nearby?.length ? e.nearby : [e]).filter((p) => Date.now() - (rejected.get(p.mac) ?? 0) > REJECT_MS)
        if (!people.length) return
        index = 0
        // The engine records each person's lines before it sends the login.
        for (const p of people)
          addRecorded([`Is this you, ${p.name}?`, `Welcome back, ${p.name}.`, `Workout saved, ${p.name}.`, p.name])
        return ask(people[0])
      }
      // Mic is closed while the app speaks, so it never answers its own question.
      if (e.type === 'voice' && orb.state === 'listening') {
        if (e.cmd === 'yes') answer(true)
        if (e.cmd === 'no' || e.cmd === 'back') answer(false)
      }
      if (e.type === 'gesture') {
        if (e.g === 'thumbsUp') answer(true)
        if (e.g === 'thumbsDown' || e.g === 'palm') answer(false)
        // swipeL/R only come from the Mac remote's arrow keys
        if (e.g === 'swipeL') browse(1)
        if (e.g === 'swipeR') browse(-1)
      }
    },
    leave: () => window.speechSynthesis?.cancel(),
  }
}
