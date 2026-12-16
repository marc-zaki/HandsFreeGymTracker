// What the app knows about the person and the workout. Filled by login (Bluetooth), voice setup
// and each set. Memory only: Phase 2 has no backend.
export type RepMark = 'ok' | 'warn' | 'fault'
export type SetResult = { exercise: string; reps: RepMark[]; faults: (string | null)[]; tempo: number; moves: (string | null)[] }

export const profile = {
  name: '',
  device: '',
  height: 0,
  weight: 0,
  exercise: '',
  distance: 1, // metres from the phone, as last reported by the camera
  sets: [] as SetResult[],
  restEndsAt: 0,
  // Phase IV
  returning: false, // a stored profile was found at login
  lastExercise: '',
  setsToday: 0,
  restTotal: 0, // seconds of the current rest (longer when the user looks tired or sad)
  calm: false, // the user looked angry or frustrated: fewer spoken corrections
  heatmap: {} as Record<string, number[]>, // stored gaze heatmap from earlier sessions
}

// The user must stand in this band for the whole body to be in view (Phase I, 03).
export const ZONE = { min: 2.2, max: 2.8 }
// Near/far layout hysteresis: far beyond 1.8 m, near within 1.4 m, each held for 1 s.
export const FAR_AT = 1.8
export const NEAR_AT = 1.4
export const REST_S = 90

export const formScore = (reps: RepMark[]) =>
  reps.length ? Math.round((reps.reduce((n, r) => n + (r === 'ok' ? 1 : r === 'warn' ? 0.5 : 0), 0) / reps.length) * 100) : 0

export const faultInfo: Record<string, { label: string; say: string; mark: RepMark }> = {
  kneesOut: { label: 'Knees out', say: 'Push your knees out.', mark: 'fault' },
  depth: { label: 'Go lower', say: 'Go a little lower.', mark: 'warn' },
}
