import { existsSync, readFileSync } from 'node:fs'
import net from 'node:net'
import { defineConfig, type ViteDevServer } from 'vite'

// The dev server doubles as:
//  1. the simulator relay: the Mac remote (?remote) sends events, the phone receives them;
//  2. the bridge to the Python engine: phone camera frames go to engine/hub.py over a TCP socket,
//     and the engine's events come back to the phone. The phone can't open raw sockets itself.
const HUB = { host: '127.0.0.1', port: 9000 }

const bridge = (server: ViteDevServer) => {
  let hub: net.Socket | null = null
  let buf = ''
  const connect = () => {
    const s = net.createConnection(HUB, () => {
      hub = s
      s.write(JSON.stringify({ kind: 'hello', role: 'bridge' }) + '\n')
      server.config.logger.info('[engine] connected to hub')
    })
    s.on('data', (d) => {
      buf += d
      let i
      while ((i = buf.indexOf('\n')) >= 0) {
        const msg = JSON.parse(buf.slice(0, i))
        buf = buf.slice(i + 1)
        if (msg.kind === 'event') server.ws.send('sim:event', msg.event)
      }
    })
    s.on('error', () => {})
    s.on('close', () => {
      hub = null
      setTimeout(connect, 2000) // engine not running yet: keep trying quietly
    })
  }
  connect()
  return (msg: object) => hub?.write(JSON.stringify(msg) + '\n')
}

const cert = new URL('./.cert/', import.meta.url)

export default defineConfig({
  server: {
    // The phone opens the Mac by its Bonjour name (stable when the IP changes); Vite only lets
    // known hosts open the live connection, so allow *.local.
    allowedHosts: ['.local'],
    // iOS only gives web pages the camera over HTTPS (self-signed cert in app/.cert).
    https: existsSync(new URL('key.pem', cert))
      ? { key: readFileSync(new URL('key.pem', cert)), cert: readFileSync(new URL('cert.pem', cert)) }
      : undefined,
  },
  plugins: [
    {
      name: 'sim-relay',
      configureServer(server) {
        for (const channel of ['sim:event', 'sim:back', 'sim:screen', 'sim:hello'])
          server.ws.on(channel, (data) => server.ws.send(channel, data))
        // The phone's own log (events received, speech, errors) lands in the dev server output.
        server.ws.on('sim:log', (data) => console.log(`[phone] ${data}`))

        // NO_BRIDGE=1: a second dev server (tests) must not take the engine's bridge slot.
        const toHub = process.env.NO_BRIDGE ? () => {} : bridge(server)
        server.ws.on('sim:frame', (data) => toHub({ kind: 'frame', ...data }))
        server.ws.on('sim:screen', (data) => toHub({ kind: 'screen', ...data }))
        // Phase IV: profile CRUD from the phone (login, set results, heatmap, delete) to engine/profiles.py
        server.ws.on('sim:profile', (data) => toHub({ kind: 'profile', ...data }))
      },
    },
  ],
})
