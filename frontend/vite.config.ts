import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // One test reads the agent list of the backend, which is outside this folder.
  server: { host: '127.0.0.1', fs: { allow: ['.', '../backend/dagsmith'] }, proxy: { '/api': loadEnv('', '.', 'DAGSMITH_').DAGSMITH_API ?? 'http://127.0.0.1:8765' } },
  test: { environment: 'jsdom' },
})
