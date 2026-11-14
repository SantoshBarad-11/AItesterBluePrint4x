import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { langflowProxy } from './server/langflowProxy.js'

export default defineConfig(({ mode }) => {
  // '' prefix -> read every key from .env / the shell, not just VITE_* ones.
  const env = loadEnv(mode, process.cwd(), '')

  return {
    plugins: [react(), langflowProxy(env)],
    server: { port: 5173 },
  }
})
