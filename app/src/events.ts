// The one contract between inputs and screens. The simulator emits these now;
// the Python engine (Bluetooth, camera, speech) sends the same JSON over a WebSocket later.
export type VoiceCmd = 'yes' | 'no' | 'back' | 'pause' | 'skip' | 'done' | 'nextSet'
export type Gesture = 'thumbsUp' | 'thumbsDown' | 'palm' | 'swipeL' | 'swipeR' | 'swipeU' | 'swipeD' | 'point'

export type AppEvent =
  | {
      type: 'login:found'
      name: string
      device: string
      mac: string
      // Everyone in Bluetooth range, closest first (the first one is name/device/mac above).
      nearby?: { name: string; device: string; mac: string; rssi: number }[]
    }
  | { type: 'voice'; cmd: VoiceCmd }
  | { type: 'voice:answer'; text: string; confidence: number }
  | { type: 'gesture'; g: Gesture }
  | { type: 'hand'; x: number; y: number; shape?: string | null } // palm position, 0..1 in the camera frame
  | { type: 'distance'; m: number }
  | { type: 'pose:still' }
  | { type: 'rep'; move?: string | null; score?: number } // move: DollarPy's classification
  | { type: 'move'; exercise: string } // reps of a different exercise than the selected one
  | { type: 'fault'; kind: string }
  | { type: 'bodyLost' }

const subs = new Set<(e: AppEvent) => void>()

export const on = (fn: (e: AppEvent) => void) => {
  subs.add(fn)
  return () => subs.delete(fn)
}

export const emit = (e: AppEvent) => subs.forEach((fn) => fn(e))
