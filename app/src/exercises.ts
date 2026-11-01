// Exercise library. Each pose is a stick figure in a 100 × 140 box, drawn from joint points;
// the set review replay will draw the tracked skeleton the same way.
type P = [number, number]
export type Pose = { head: P; neck: P; hip: P; hands: [P, P]; elbows: [P, P]; knees: [P, P]; feet: [P, P] }

export type Exercise = { id: string; name: string; short: string; face: 'Front' | 'Side'; reps: number; pose: Pose }

export const exercises: Exercise[] = [
  {
    id: 'curl', name: 'Bicep curl', short: 'curl', face: 'Front', reps: 10,
    pose: { head: [50, 14], neck: [50, 30], hip: [50, 78], elbows: [[34, 56], [66, 56]], hands: [[38, 36], [62, 36]], knees: [[42, 106], [58, 106]], feet: [[40, 134], [60, 134]] },
  },
  {
    id: 'squat', name: 'Squat', short: 'squat', face: 'Front', reps: 10,
    pose: { head: [50, 30], neck: [50, 46], hip: [50, 88], elbows: [[30, 56], [70, 56]], hands: [[22, 44], [78, 44]], knees: [[28, 104], [72, 104]], feet: [[32, 134], [68, 134]] },
  },
  {
    id: 'press', name: 'Shoulder press', short: 'press', face: 'Front', reps: 10,
    pose: { head: [50, 26], neck: [50, 42], hip: [50, 88], elbows: [[30, 30], [70, 30]], hands: [[32, 6], [68, 6]], knees: [[44, 112], [56, 112]], feet: [[42, 134], [58, 134]] },
  },
  {
    id: 'pushup', name: 'Push-up', short: 'push-up', face: 'Side', reps: 12,
    // A flat plank, arms straight down to the floor: head and feet level with the hands.
    pose: { head: [12, 48], neck: [26, 58], hip: [62, 76], elbows: [[30, 78], [34, 78]], hands: [[28, 98], [32, 98]], knees: [[80, 87], [82, 87]], feet: [[98, 98], [100, 98]] },
  },
]

const SVG = 'http://www.w3.org/2000/svg'

export const figure = (pose: Pose, cls = 'figure') => {
  const svg = document.createElementNS(SVG, 'svg')
  svg.setAttribute('viewBox', '0 0 100 140')
  svg.setAttribute('class', cls)
  svg.setAttribute('aria-hidden', 'true')
  const bones: [P, P][] = [
    [pose.neck, pose.hip],
    ...([0, 1] as const).flatMap((s): [P, P][] => [
      [pose.neck, pose.elbows[s]], [pose.elbows[s], pose.hands[s]],
      [pose.hip, pose.knees[s]], [pose.knees[s], pose.feet[s]],
    ]),
  ]
  for (const [a, b] of bones) {
    const l = document.createElementNS(SVG, 'line')
    l.setAttribute('x1', String(a[0]))
    l.setAttribute('y1', String(a[1]))
    l.setAttribute('x2', String(b[0]))
    l.setAttribute('y2', String(b[1]))
    svg.append(l)
  }
  const head = document.createElementNS(SVG, 'circle')
  head.setAttribute('cx', String(pose.head[0]))
  head.setAttribute('cy', String(pose.head[1]))
  head.setAttribute('r', '9')
  svg.append(head)
  return svg
}
