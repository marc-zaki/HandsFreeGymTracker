// The hand cursor: where the camera sees your palm, drawn on the screen like a mirror (raise your
// hand, it rises; move it to your right, it moves right). It shows the system's state: a ring while
// a hand is tracked, brighter when it is over a target. Phase I, "dwell cursor: tracking".
const frame = () => document.getElementById('frame')!

let el: HTMLElement | null = null
let hideTimer = 0
let pos = { x: 0, y: 0 } // client pixels, smoothed
let seen = false

export type Hand = { x: number; y: number; shape?: string | null }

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
  el.classList.toggle('is-object', hand.shape === 'object') // Phase IV: the YOLO object moves it too
  // No update for 0.5 s: the hand has gone.
  clearTimeout(hideTimer)
  hideTimer = window.setTimeout(hideCursor, 500)
}

// The active screen can ask to be told when the hand goes away (to un-highlight its targets).
let onLost: (() => void) | null = null
export const whenCursorLost = (fn: (() => void) | null) => (onLost = fn)

export const hideCursor = () => {
  seen = false
  el?.classList.remove('is-on', 'is-hot')
  onLost?.()
}

export const cursorOver = (target: Element, margin = 12) => {
  if (!el?.classList.contains('is-on')) return false
  const r = target.getBoundingClientRect()
  return pos.x > r.left - margin && pos.x < r.right + margin && pos.y > r.top - margin && pos.y < r.bottom + margin
}

export const heatCursor = (hot: boolean) => el?.classList.toggle('is-hot', hot)

// Pointing at on-screen targets: hold the cursor over one and it fires, then repeats while held.
// Position, not speed, so it works at any frame rate and a shaky hand cannot misfire (the target
// must be held for `dwell` ms, and it is easy to stay on once you are on it: `stay` px of drift).
// getTargets is a function because screens rebuild their targets as they redraw.
export const pointer = (
  getTargets: () => Record<string, HTMLElement>,
  onStep: (id: string, steps: number) => void,
  opts: { dwell?: number; repeat?: number; stay?: number } = {},
) => {
  const { dwell = 600, repeat = 450, stay = 40 } = opts
  let hover = { id: '', since: 0, last: 0, steps: 0 }
  const paint = (id: string) => {
    for (const [k, t] of Object.entries(getTargets())) t.classList.toggle('is-hot', k === id)
    heatCursor(id !== '')
  }
  whenCursorLost(() => {
    hover = { id: '', since: 0, last: 0, steps: 0 }
    paint('')
  })
  return {
    /** Call on every hand event. */
    update(now = Date.now()) {
      let id = ''
      for (const [k, t] of Object.entries(getTargets())) {
        if (cursorOver(t, hover.id === k ? stay : 0)) {
          id = k
          break
        }
      }
      paint(id)
      if (id !== hover.id) hover = { id, since: now, last: now, steps: 0 }
      else if (id && now - hover.since > dwell && now - hover.last > repeat) {
        hover.last = now
        onStep(id, hover.steps++)
      }
    },
  }
}
