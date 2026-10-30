// Records every line the app speaks with a macOS voice, into public/voice/*.mp3.
// iOS mutes the browser's own speech, but plays these like any media.
//   npm run voice                      (default voice below)
//   VOICE="Zoe (Premium)" npm run voice
// Premium voices: System Settings → Accessibility → Spoken Content → System voice → Manage Voices.
import { execFileSync } from 'node:child_process'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const voice = process.env.VOICE ?? 'Zoe (Premium)'
const lines = JSON.parse(readFileSync(new URL('../src/voice-lines.json', import.meta.url)))
const slug = (t) => t.toLowerCase().replace(/[^a-z0-9.]+/g, '-').replace(/^-|-$/g, '')
const dir = fileURLToPath(new URL('../public/voice/', import.meta.url))
const tmp = `${dir}.tmp.aiff`
const marker = `${dir}.voice`

const installed = execFileSync('say', ['-v', '?']).toString()
if (!installed.includes(voice)) {
  console.error(`Voice "${voice}" is not installed. Download it in System Settings → Accessibility → Spoken Content → System voice → Manage Voices, or pick another with VOICE="…".`)
  process.exit(1)
}
// A different voice re-records everything.
const fresh = !existsSync(marker) || readFileSync(marker, 'utf8') !== voice

for (const line of lines) {
  const out = `${dir}${slug(line)}.mp3`
  if (!fresh && existsSync(out)) continue
  execFileSync('say', ['-v', voice, '-o', tmp, line])
  execFileSync('ffmpeg', ['-loglevel', 'error', '-y', '-i', tmp, '-ac', '1', '-ar', '24000', '-b:a', '64k', out])
  console.log(out)
}
execFileSync('rm', ['-f', tmp])
writeFileSync(marker, voice)
console.log(`Done: ${lines.length} lines in "${voice}".`)
