import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The FastAPI backend owns :8012 and serves everything under /api. Proxying means
// the browser never needs CORS or a hard-coded host, and the same bundle works
// behind Caddy on the droplet.
export default defineConfig({
  plugins: [react()],
  server: {
    // Bind IPv4 explicitly: `localhost` can resolve to ::1 only, which makes
    // http://127.0.0.1:5175 refuse connections and confuses the API proxy.
    host: '127.0.0.1',
    port: 5175,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8012',
        changeOrigin: true,
      },
    },
  },
})
