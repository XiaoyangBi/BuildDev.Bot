import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const host = 'http://127.0.0.1:8765'
const devOrigins = new Set(['http://127.0.0.1:5173', 'http://localhost:5173'])

export default defineConfig({
  base: './',
  plugins: [react()],
  server: {
    host: '127.0.0.1', port: 5173, strictPort: true, cors: false,
    proxy: {
      '^/rpc$': {
        target: host, changeOrigin: true, ws: true,
        configure(proxy) {
          proxy.on('proxyReqWs', (outgoing, request, socket) => {
            const origin = request.headers.origin
            if (!origin || !devOrigins.has(origin) || origin !== 'http://' + request.headers.host) {
              outgoing.destroy()
              socket.destroy()
              return
            }
            outgoing.setHeader('Origin', host)
          })
        },
      },
      '^/(artifacts/[^/]+/content|chat-files/[^/]+/[^/]+|computer/screenshots/[^/]+)$': {
        target: host, changeOrigin: true,
      },
    },
  },
})
