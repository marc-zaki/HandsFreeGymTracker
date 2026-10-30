import { defineConfig } from 'vite'

// The dev server doubles as the simulator relay: the Mac remote (?remote) sends events and the
// phone receives them over Vite's own WebSocket, so no extra server is needed for Phase 2.
export default defineConfig({
  plugins: [
    {
      name: 'sim-relay',
      configureServer(server) {
        for (const channel of ['sim:event', 'sim:back', 'sim:screen', 'sim:hello'])
          server.ws.on(channel, (data) => server.ws.send(channel, data))
        // The phone's own log (events received, speech, errors) lands in the dev server output.
        server.ws.on('sim:log', (data) => console.log(`[phone] ${data}`))
      },
    },
  ],
})
