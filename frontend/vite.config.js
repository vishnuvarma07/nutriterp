import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const apiTarget = process.env.NUTRITERP_API_TARGET || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      // Forward API calls to the Django dev server
      '/menu': apiTarget,
      '/api': apiTarget,
    },
  },
})
