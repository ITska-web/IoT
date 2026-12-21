import path from 'node:path'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// Ключ X-API-Key добавляется на стороне dev-сервера, в браузер он не попадает.
// Настройки (VITE_PROXY, SERVERGUARD_API_KEY) подтягиваются из корневого .env (../.env).
export default defineConfig(({ mode }) => {
  const rootEnv = loadEnv(mode, path.resolve(__dirname, '..'), '')
  const localEnv = loadEnv(mode, process.cwd(), '')
  const env = { ...rootEnv, ...localEnv }
  const target = env.VITE_PROXY || 'http://localhost:8000'
  const apiKey = env.SERVERGUARD_API_KEY || ''
  return {
    plugins: [react()],
    server: {
      proxy: {
        '/api': {
          target, changeOrigin: true,
          configure: (proxy) => {
            proxy.on('proxyReq', (req) => { if (apiKey) req.setHeader('X-API-Key', apiKey) })
          },
        },
      },
    },
  }
})
