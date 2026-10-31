// The hand cursor: where the camera sees your palm, drawn on the screen like a mirror (raise your
// hand, it rises; move it to your right, it moves right). It shows the system's state: a ring while
// a hand is tracked, brighter when it is over a target. Phase I, "dwell cursor: tracking".
const frame = () => document.getElementById('frame')!

let el: HTMLElement | null = null
let hideTimer = 0
let pos = { x: 0, y: 0 } // client pixels, smoothed
let seen = false

export type Hand = { x: number; y: number }

export const moveCursor = (hand: Hand) => {
  const f = frame().getBoundingClientRect()
  // Camera frames are not mirrored, the screen is a mirror: flip x.
  const x = f.left + (1 - hand.x) * f.width
  const y = f.top + hand.y * f.height
  // Light smoothing: a steady cursor is easier to hold over a target.
  pos = seen ? { x: pos.x + (x - pos.x) * 0.5, y: pos.y + (y - pos.y) * 0.5 } : { x, y }
  seen = true
  if (!el) {
    el = document.createElement('div')
    el.className = 'cursor'
    el.setAttribute('aria-hidden', 'true')
    document.body.append(el)
  }
  el.style.transform = `translate(${pos.x}px, ${pos.y}px)`
  el.classList.add('is-on')
  // No update for 0.5 s: the hand has gone.
  clearTimeout(hideTimer)
  hideTimer = window.setTimeout(hideCursor, 500)
}

export const hideCursor = () => {
  seen = false
  el?.classList.remove('is-on', 'is-hot')
}

export const cursorOver = (target: Element, margin = 12) => {
  if (!el?.classList.contains('is-on')) return false
  const r = target.getBoundingClientRect()
  return pos.x > r.left - margin && pos.x < r.right + margin && pos.y > r.top - margin && pos.y < r.bottom + margin
}

export const heatCursor = (hot: boolean) => el?.classList.toggle('is-hot', hot)
