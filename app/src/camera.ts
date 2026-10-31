import { phoneLog } from './sim'

// Phone front camera → small JPEG frames → dev server → engine/hub.py → pose.py (MediaPipe).
// Frames are processed and dropped; nothing is stored (Phase I: skeleton only, never video).
const FPS = 12
const WIDTH = 480 // hands need the pixels: at 1 m a hand is only ~10% of the frame

const toBase64 = (b: Blob) =>
  new Promise<string>((resolve) => {
    const r = new FileReader()
    r.onload = () => resolve((r.result as string).split(',')[1])
    r.readAsDataURL(b)
  })

let started = false

export const startCamera = async () => {
  const relay = import.meta.hot
  if (started || !relay) return
  started = true
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } },
      audio: false,
    })
    // iOS only plays a camera stream into a video element that is in the page.
    const video = document.createElement('video')
    video.className = 'camera-feed'
    video.playsInline = true
    video.muted = true
    video.srcObject = stream
    document.body.append(video)
    await video.play()

    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d')!
    let busy = false
    setInterval(() => {
      if (busy || !video.videoWidth) return
      canvas.width = WIDTH
      canvas.height = Math.round((WIDTH * video.videoHeight) / video.videoWidth)
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
      busy = true
      canvas.toBlob(
        async (blob) => {
          if (blob) relay.send('sim:frame', { t: Date.now(), jpg: await toBase64(blob) })
          busy = false
        },
        'image/jpeg',
        0.6,
      )
    }, 1000 / FPS)
    phoneLog(`camera on ${video.videoWidth}×${video.videoHeight}, sending ${WIDTH}px at ${FPS} fps`)
  } catch (e) {
    started = false
    phoneLog(`camera failed: ${e}`)
  }
}
