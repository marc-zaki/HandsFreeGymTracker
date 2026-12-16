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
  | { type: 'gesture'; g: Gesture; src?: 'object' } // src "object": made with the tracked object (YOLO), not the hand
  | { type: 'hand'; x: number; y: number; shape?: string | null } // palm position, 0..1 in the camera frame
  | { type: 'distance'; m: number }
  | { type: 'pose:still' }
  | { type: 'rep'; move?: string | null; score?: number } // move: DollarPy's classification
  | { type: 'move'; exercise: string } // reps of a different exercise than the selected one
  | { type: 'fault'; kind: string }
  | { type: 'bodyLost' }
  // Phase IV
  | { type: 'face:id'; name: string; confidence: number } // face identification ("unknown" if not enrolled)
  | { type: 'emotion'; label: string; score: number } // DeepFace dominant emotion
  | { type: 'gaze'; x: number; y: number; cell: number } // where on the screen the user looks; cell = row*3 + col (3 x 4)
  | { type: 'object'; label: string; x: number; y: number; w: number; h: number; id: number } // YOLO tracked object
  | { type: 'action'; source: 'object' | 'skeleton'; move: string | null; score: number } // $1 action recognition
  | {
      type: 'profile:loaded'
      name: string
      height: number
      weight: number
      returning: boolean
      lastScreen: string
      lastExercise: string
      setsToday: number
      totalSets: number
      totalReps: number
      heatmap: Record<string, number[]>
    }
  | { type: 'profile:deleted'; name: string }

const subs = new Set<(e: AppEvent) => void>()

export const on = (fn: (e: AppEvent) => void) => {
  subs.add(fn)
  return () => subs.delete(fn)
}

export const emit = (e: AppEvent) => subs.forEach((fn) => fn(e))
