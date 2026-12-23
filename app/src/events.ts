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
  | { type: 'gesture'; g: Gesture; src?: string }
  | { type: 'hand'; x: number; y: number; shape?: string | null } // palm position, 0..1 in the camera frame
  | { type: 'distance'; m: number }
  | { type: 'pose:still' }
  | { type: 'rep'; move?: string | null; score?: number } // move: DollarPy's classification
  | { type: 'move'; exercise: string } // reps of a different exercise than the selected one
  | { type: 'fault'; kind: string }
  | { type: 'bodyLost' }
  | { type: 'noObject' } // a curl/press rep finished with no bottle in view, so it was not counted (pose.py)
  // --- Phase IV ---
  | { type: 'face:id'; name: string; confidence: number } // name 'unknown' if no match (Shahd)
  | { type: 'emotion'; label: Emotion; score: number } // (Shahd)
  | { type: 'gaze'; x: number; y: number; cell: number } // x,y 0..1; cell = row*3 + col on a 3x4 grid (Susanna)
  | { type: 'heatmap' } // show/hide the gaze heatmap (Mac remote key 7)
  | { type: 'object'; label: string; x: number; y: number; w: number; h: number; id: number } // YOLO (Muhammad)
  | { type: 'action'; source: 'object' | 'skeleton'; move: string; score: number } // $1 / DollarPy (Muhammad)
  | ({ type: 'profile:loaded' } & ProfileLoaded) // (Marc)

export type Emotion = 'happy' | 'sad' | 'angry' | 'fear' | 'surprise' | 'disgust' | 'neutral'

// What the profiles part (engine/profiles.py) sends the phone after login.
export type ProfileLoaded = {
  name: string
  height: number | null
  weight: number | null
  returning: boolean // had a saved profile before this login
  lastScreen: string | null
  lastExercise: string | null
  setsToday: number
  totalSets: number
  totalReps: number
  heatmap: Record<string, number[]> // screen id -> 12 gaze counts (3 columns x 4 rows)
}

const subs = new Set<(e: AppEvent) => void>()

export const on = (fn: (e: AppEvent) => void) => {
  subs.add(fn)
  return () => subs.delete(fn)
}

export const emit = (e: AppEvent) => subs.forEach((fn) => fn(e))
