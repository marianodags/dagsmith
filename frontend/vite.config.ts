import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { host: '127.0.0.1', proxy: { '/api': loadEnv('', '.', 'DAGSMITH_').DAGSMITH_API ?? 'http://127.0.0.1:8765' } },
  test: { environment: 'jsdom' },
})
