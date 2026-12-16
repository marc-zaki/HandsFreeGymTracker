import { CircleAlert, Play, ThumbsDown, ThumbsUp, TriangleAlert, Trophy } from 'lucide'
import type { Screen } from '../main'
import { exercises, figure } from '../exercises'
import { FAR_AT, faultInfo, formScore, profile } from '../profile'
import { afterHold, gesturePill, h, icon, micOrb, setFrame, speak } from '../ui'
import { sendProfile } from '../sim'

// 06 · Set review (NEAR). Scores, a skeleton replay (never video), and the reps that need attention.
// The flagged reps play one after another by themselves (nothing to steer), looping every 3 s;
// Play replays the current one.
export const review = (go: (id: string) => void): Screen => {
  const set = profile.sets[profile.sets.length - 1]
  const x = exercises.find((e) => e.id === set?.exercise) ?? exercises[1]
  const el = h('section', 'screen near review')
  const orb = micOrb()
  const top = h('header', 'topbar')
  top.append(h('h1', 't-title', `Set ${profile.sets.length}`), orb.el)

  const reps = set?.reps ?? []
  const stat = (label: string, value: string, cls = '') => {
    const row = h('div', `stat ${cls}`)
    row.append(h('span', 'stat-value', value), h('span', 't-body muted', label))
    return row
  }
  const ok = reps.filter((r) => r === 'ok').length
  const stats = h('div', 'stats is-row')
  stats.append(
    stat('Form', `${formScore(reps)}%`),
    stat('Clean', `${ok}/${reps.length}`),
    stat('Tempo', set?.tempo ? `${set.tempo.toFixed(1)} s` : '–'),
  )

  const flagged = reps.map((r, i) => (r === 'ok' ? -1 : i)).filter((i) => i >= 0)
  let focus = 0

  const strip = h('div', 'repstrip')
  const cells = reps.map((r, i) => {
    const c = h('span', `rc is-${r}`)
    c.append(h('span', 'rc-n', String(i + 1)))
    if (r !== 'ok') c.append(icon(r === 'fault' ? CircleAlert : TriangleAlert, 'rc-icon'))
    strip.append(c)
    return c
  })

  const replay = h('div', 'replay')
  const repNo = h('p', 't-body muted')
  const caption = h('p', 't-body replay-caption')
  const side = h('div', 'replay-side')
  const play = h('div', 'play')
  play.append(icon(Play, 'play-icon'))
  play.addEventListener('click', () => playIt())
  const stage = h('div', 'replay-stage')
  side.append(repNo, caption, play)
  replay.append(stage, side)

  const pills = h('div', 'pills')
  pills.append(gesturePill(ThumbsUp, 'Next set', 'thumbsUp'))
  // DollarPy's verdict over the set: the movement most reps were recognised as.
  const seen = (set?.moves ?? []).filter(Boolean) as string[]
  const top1 = seen.sort((a, b) => seen.filter((m) => m === b).length - seen.filter((m) => m === a).length)[0]
  const detected = h('p', 't-body muted detected')
  if (top1) {
    const name = exercises.find((e) => e.id === top1)?.short ?? top1
    detected.textContent = `Detected: ${name}`
    detected.classList.toggle('is-match', top1 === set.exercise)
  }
  el.append(top, stats, ...(top1 ? [detected] : []), strip, flagged.length ? replay : h('p', 't-body clean', 'Every rep clean'), pills)
  if (!flagged.length) el.querySelector('.clean')?.prepend(icon(Trophy, 'icon-inline'))

  const drawFocus = () => {
    if (!flagged.length) return
    const i = flagged[focus]
    cells.forEach((c, n) => c.classList.toggle('is-focus', n === i))
    const kind = set.faults[i]
    const info = kind ? faultInfo[kind] : null
    // The replay pose: knees drawn caving in for the knees fault, shallow for depth.
    const p = structuredClone(x.pose)
    if (kind === 'kneesOut') p.knees = [[42, p.knees[0][1]], [58, p.knees[1][1]]]
    if (kind === 'depth') p.hip = [p.hip[0], p.hip[1] - 12]
    const fig = figure(p, `figure replay-fig is-${info?.mark ?? 'ok'}`)
    stage.replaceChildren(fig)
    repNo.textContent = `Rep ${i + 1}`
    caption.textContent = info?.label ?? 'Check'
    caption.className = `t-body replay-caption is-${info?.mark ?? 'ok'}`
  }

  const playIt = () => {
    const fig = stage.querySelector('.replay-fig')
    fig?.classList.remove('is-playing')
    void (fig as HTMLElement | null)?.getBoundingClientRect()
    fig?.classList.add('is-playing')
  }

  let ending = false
  const far = afterHold(1000)
  setFrame('listening')
  drawFocus()
  // When rest runs out the next set begins, as in Phase I (rest ends → 03b).
  const restTimer = window.setInterval(() => !ending && Date.now() > profile.restEndsAt && go('03b'), 1000)
  // The flagged reps play one after another, looping every 3 s; nothing to steer.
  const cycle = window.setInterval(() => {
    if (ending || flagged.length < 2) return
    focus = (focus + 1) % flagged.length
    drawFocus()
    playIt()
  }, 3000)
  playIt()
  speak(flagged.length ? [String(flagged.length), flagged.length === 1 ? 'rep needs attention.' : 'reps need attention.'] : 'Every rep was clean.', orb)

  return {
    el,
    handle(e) {
      if (e.type === 'distance') {
        profile.distance = e.m
        far(e.m > FAR_AT, () => go('05'))
      }
      if (e.type === 'gesture') {
        // swipeL/R only come from the Mac remote's arrow keys
        if (e.g === 'swipeL' && flagged.length) (focus = (focus + 1) % flagged.length), drawFocus()
        if (e.g === 'swipeR' && flagged.length) (focus = (focus - 1 + flagged.length) % flagged.length), drawFocus()
        if (e.g === 'point') playIt()
        if (e.g === 'thumbsUp') ending ? go('end') : go('03b')
        if (e.g === 'thumbsDown' && ending) cancelEnd()
        if (e.g === 'palm') askEnd()
      }
      if (e.type === 'voice' && orb.state === 'listening') {
        if (e.cmd === 'nextSet') go('03b')
        if (e.cmd === 'done') askEnd()
        if (e.cmd === 'yes' && ending) go('end')
        if (e.cmd === 'no' && ending) cancelEnd()
      }
    },
    leave: () => {
      clearInterval(restTimer)
      clearInterval(cycle)
      far(false, () => {})
      window.speechSynthesis?.cancel()
    },
  }

  // Ending the workout asks for a thumbs up first.
  function askEnd() {
    if (ending) return
    ending = true
    el.classList.add('is-ending')
    pills.replaceChildren(gesturePill(ThumbsUp, 'End', 'thumbsUp'), gesturePill(ThumbsDown, 'No', 'thumbsDown'))
    setFrame('adjust')
    speak('End the workout? Thumbs up to end.', orb)
  }
  function cancelEnd() {
    ending = false
    el.classList.remove('is-ending')
    pills.replaceChildren(gesturePill(ThumbsUp, 'Next set', 'thumbsUp'))
    setFrame('listening')
  }
}

// Workout saved: totals for the session, then start another.
export const end = (go: (id: string) => void): Screen => {
  const el = h('section', 'screen near end')
  const orb = micOrb()
  const top = h('header', 'topbar')
  top.append(orb.el)
  const all = profile.sets.flatMap((s) => s.reps)
  const stats = h('div', 'stats')
  const row = (label: string, value: string) => {
    const r = h('div', 'stat')
    r.append(h('span', 't-body muted', label), h('span', 'stat-value', value))
    return r
  }
  stats.append(row('Sets', String(profile.sets.length)), row('Reps', String(all.length)), row('Form', `${formScore(all)}%`))
  const pills = h('div', 'pills')
  const normalPills = () => pills.replaceChildren(gesturePill(ThumbsUp, 'New workout', 'thumbsUp'), gesturePill(ThumbsDown, 'Delete me', 'thumbsDown'))
  normalPills()
  el.append(top, h('h1', 't-title', 'Workout saved'), stats, pills)
  setFrame('ready')
  speak(`Workout saved, ${profile.name || 'nice work'}.`, orb)

  const again = () => {
    profile.sets = []
    go('02')
  }
  // Phase IV, CRUD Delete: thumbs down asks, a second thumbs down deletes the stored profile;
  // thumbs up (or nothing for 6 s) keeps it.
  let deleting = false
  let undo = 0
  const askDelete = () => {
    deleting = true
    pills.replaceChildren(gesturePill(ThumbsDown, 'Delete', 'thumbsDown'), gesturePill(ThumbsUp, 'Keep', 'thumbsUp'))
    setFrame('adjust')
    speak('Delete your profile? Thumbs down again to delete.', orb)
    undo = window.setTimeout(keep, 6000)
  }
  const keep = () => {
    deleting = false
    clearTimeout(undo)
    normalPills()
    setFrame('ready')
  }
  const remove = () => {
    clearTimeout(undo)
    sendProfile({ op: 'delete', name: profile.name })
    Object.assign(profile, { name: '', device: '', height: 0, weight: 0, exercise: '', sets: [], returning: false, heatmap: {} })
    setFrame('ready')
    speak('Profile deleted.', orb).then(() => go('00'))
  }
  return {
    el,
    handle(e) {
      const yes = (e.type === 'gesture' && e.g === 'thumbsUp') || (e.type === 'voice' && e.cmd === 'yes' && orb.state === 'listening')
      const no = (e.type === 'gesture' && e.g === 'thumbsDown') || (e.type === 'voice' && e.cmd === 'no' && orb.state === 'listening')
      if (deleting) return yes ? keep() : no ? remove() : undefined
      if (yes) again()
      else if (no) askDelete()
    },
    leave: () => window.speechSynthesis?.cancel(),
  }
}
