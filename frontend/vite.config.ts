import { fileURLToPath, URL } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const api = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  // The Python API serves the built pages, so running it needs no Node.
  build: {
    outDir: '../src/web',
    emptyOutDir: true,
    rolldownOptions: { input: ['index.html', 'try/index.html', 'pipeline/index.html'] },
  },
  server: { proxy: { '/count': api, '/codes': api, '/drugs': api, '/total': api, '/docs': api, '/openapi.json': api } },
})
